"""Worker setting consistency: pin labels must match running counts."""

from datetime import datetime, timedelta

from control_center.backends.local_queue import parse_export
from control_center.backends.mock.local_queue import fixture
from tests.control_center.test_local_queue import NOW, export


def _running_task() -> dict:
    """The first running task from the fixture, with valid shape."""
    base = fixture(NOW)
    for task in base["tasks"]:
        if task["state"] == "running":
            return dict(task)
    raise RuntimeError("no running task in fixture")


class TestGoodWorkersSetting:
    """workers=4 with all three optional fields set."""

    def test_all_fields_present(self) -> None:
        """All three optional fields plus workers==4."""
        data = export(
            workers=4,
            workers_pinned=True,
            workers_reason="override",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers == 4
        assert result.workers_pinned is True
        assert result.workers_reason == "override"
        assert result.workers_since == NOW

    def test_workers_since_is_datetime(self) -> None:
        """workers_since is parsed as a datetime from the ISO string."""
        data = export(
            workers=4,
            workers_pinned=True,
            workers_reason="override",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert isinstance(result.workers_since, datetime)
        assert result.workers_since.tzinfo is not None


class TestMissingWorkers:
    """When workers is absent, all three optional fields are None."""

    def test_no_workers_key(self) -> None:
        """Legacy fixture with one running task and NO workers key."""
        data = export()
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None
        assert result.workers_since is None

    def test_workers_absent(self) -> None:
        """workers key present as None, optional fields all None."""
        data = export(workers=None)
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None
        assert result.workers_since is None


class TestPinnedEdgeCases:
    """Workers_pinned varies with pinned type and presence."""

    def test_false_override(self) -> None:
        """pinned is False, reason override: all metadata None."""
        data = export(
            workers=4,
            workers_pinned=False,
            workers_reason="override",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None
        assert result.workers_since is None

    def test_false_pin(self) -> None:
        """pinned is False, reason pinned: all metadata None."""
        data = export(
            workers=4,
            workers_pinned=False,
            workers_reason="pinned",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None
        assert result.workers_since is None

    def test_true_default(self) -> None:
        """pinned is True, reason default: all metadata None."""
        data = export(
            workers=4,
            workers_pinned=True,
            workers_reason="default",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None
        assert result.workers_since is None

    def test_pinned_missing(self) -> None:
        """pinned absent, reason present: pinned=None."""
        data = export(
            workers=4,
            workers_reason="override",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is None

    def test_reason_missing(self) -> None:
        """reason absent, pinned present: reason=None."""
        data = export(
            workers=4,
            workers_pinned=True,
        )
        result = parse_export(data, NOW)
        assert result.workers_reason is None

    def test_pinned_and_reason_missing(self) -> None:
        """Both pinned and reason absent: both None."""
        data = export(workers=4)
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None


class TestWorkersTypeEdgeCases:
    """Workers value with various types."""

    def test_workers_bool_true(self) -> None:
        """workers=True (bool) is not a valid int."""
        data = export(workers=True)
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None

    def test_workers_zero(self) -> None:
        """workers=0 is not valid; falls back to default."""
        data = export(workers=0)
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None

    def test_workers_negative(self) -> None:
        """workers=-1 is not valid; falls back to default."""
        data = export(workers=-1)
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None

    def test_workers_large(self) -> None:
        """workers=17 is valid int."""
        data = export(workers=17)
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None

    def test_workers_string(self) -> None:
        """workers is a string; not a valid int."""
        data = export(
            workers="4",
            workers_pinned=True,
            workers_reason="pinned",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None

    def test_workers_list(self) -> None:
        """workers is a list; not a valid int."""
        data = export(
            workers=[4],
            workers_pinned=True,
            workers_reason="pinned",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None

    def test_workers_dict(self) -> None:
        """workers is a dict; not a valid int."""
        data = export(
            workers={"count": 4},
            workers_pinned=True,
            workers_reason="pinned",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None


class TestTwoRunningTasks:
    """Two synthetic running tasks with distinct ids and workers=1."""

    def test_two_running_tasks_workers_two(self) -> None:
        """Two running tasks with workers=1: result workers=2, all settings None."""
        first = _running_task()
        second = dict(first)
        second["id"] = "synthetic-running-2"
        synthetic = export(
            tasks=[first, second],
            workers=1,
            workers_pinned=True,
            workers_reason="pinned",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(synthetic, NOW)
        assert result.workers == 2
        assert result.workers_pinned is None
        assert result.workers_reason is None
        assert result.workers_since is None


class TestMalformedTimestamp:
    """A malformed timestamp preserves a valid pair and returns timestamp None."""

    def test_bad_timestamp(self) -> None:
        """Malformed workers_since gives timestamp None."""
        data = export(
            workers=4,
            workers_pinned=True,
            workers_reason="override",
            workers_since="not-a-timestamp",
        )
        result = parse_export(data, NOW)
        assert result.workers == 4
        assert result.workers_pinned is True
        assert result.workers_reason == "override"
        assert result.workers_since is None


class TestMissingWorkersKeyWithPinnedPair:
    """Missing workers key with a valid pinned pair."""

    def test_missing_workers_with_valid_pinned(self) -> None:
        """No workers key but valid pinned pair: all metadata fields None."""
        data = export(
            workers_pinned=True,
            workers_reason="pinned",
            workers_since=NOW.isoformat(),
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is None
        assert result.workers_reason is None
        assert result.workers_since is None


class TestFutureSinceTimestamp:
    """A valid pinned pair with a future workers_since timestamp."""

    def test_future_since_returns_none(self) -> None:
        """workers=2 with future timestamp: pinned True, reason pinned, since None."""
        future = (NOW + timedelta(minutes=6)).isoformat()
        data = export(
            workers=2,
            workers_pinned=True,
            workers_reason="pinned",
            workers_since=future,
        )
        result = parse_export(data, NOW)
        assert result.workers_pinned is True
        assert result.workers_reason == "pinned"
        assert result.workers_since is None
