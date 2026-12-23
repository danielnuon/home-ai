"""Brain reads a running job's writing speed (tokens_per_second)."""

import json
from pathlib import Path
from typing import Any

from control_center.backends.local_queue_runs import _speed, parse_run, read_run

# --- _speed unit tests ---


class TestSpeed:
    """Tests for the _speed helper."""

    def test_float_41_5(self) -> None:
        """41.5 is kept as 41.5."""
        assert _speed(41.5) == 41.5

    def test_int_40(self) -> None:
        """The int 40 is kept as 40.0."""
        assert _speed(40) == 40.0

    def test_max_1000(self) -> None:
        """1000 is kept as 1000.0."""
        assert _speed(1000) == 1000.0

    def test_missing_key(self) -> None:
        """None (missing key) returns None."""
        assert _speed(None) is None

    def test_bool_true(self) -> None:
        """True (bool) returns None."""
        assert _speed(True) is None

    def test_string_number(self) -> None:
        """'41' (string) returns None."""
        assert _speed("41") is None

    def test_zero(self) -> None:
        """0 returns None."""
        assert _speed(0) is None

    def test_negative(self) -> None:
        """-1 returns None."""
        assert _speed(-1) is None

    def test_over_1000(self) -> None:
        """1000.1 returns None."""
        assert _speed(1000.1) is None

    def test_nan(self) -> None:
        """NaN returns None."""
        assert _speed(float("nan")) is None

    def test_infinity(self) -> None:
        """Infinity returns None."""
        assert _speed(float("inf")) is None

    def test_list(self) -> None:
        """[] returns None."""
        assert _speed([]) is None

    def test_dict(self) -> None:
        """{} returns None."""
        assert _speed({}) is None

    def test_huge_int(self) -> None:
        """10**400 (too large for float) returns None without raising."""
        assert _speed(10**400) is None

    def test_bool_false(self) -> None:
        """False (bool) returns None."""
        assert _speed(False) is None


# --- parse_run integration tests ---


class TestParseRunSpeed:
    """tokens_per_second flows through parse_run."""

    def _make_data(self, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build a minimal valid export dict, optionally extended."""
        base: dict[str, Any] = {
            "version": 1,
            "id": "task1",
            "attempt": 1,
            "running": False,
            "updated": "2026-01-01T00:00:00+00:00",
            "started": "2026-01-01T00:00:00+00:00",
            "step_limit": 100,
            "route": "local",
            "model": "m",
            "steps": [],
        }
        if extra:
            base.update(extra)
        return base

    def test_speed_41_5(self) -> None:
        """41.5 flows through parse_run."""
        run = parse_run(self._make_data({"tokens_per_second": 41.5}), "task1", 1)
        assert run is not None and run.tokens_per_second == 41.5

    def test_speed_int_40(self) -> None:
        """The int 40 flows through parse_run."""
        run = parse_run(self._make_data({"tokens_per_second": 40}), "task1", 1)
        assert run is not None and run.tokens_per_second == 40.0

    def test_speed_missing(self) -> None:
        """Missing tokens_per_second yields None."""
        run = parse_run(self._make_data(), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_true(self) -> None:
        """True yields None."""
        run = parse_run(self._make_data({"tokens_per_second": True}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_string(self) -> None:
        """'41' yields None."""
        run = parse_run(self._make_data({"tokens_per_second": "41"}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_zero(self) -> None:
        """0 yields None."""
        run = parse_run(self._make_data({"tokens_per_second": 0}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_negative(self) -> None:
        """-1 yields None."""
        run = parse_run(self._make_data({"tokens_per_second": -1}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_over_1000(self) -> None:
        """1000.1 yields None."""
        run = parse_run(self._make_data({"tokens_per_second": 1000.1}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_nan(self) -> None:
        """NaN yields None."""
        run = parse_run(self._make_data({"tokens_per_second": float("nan")}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_infinity(self) -> None:
        """Infinity yields None."""
        run = parse_run(self._make_data({"tokens_per_second": float("inf")}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_list(self) -> None:
        """[] yields None."""
        run = parse_run(self._make_data({"tokens_per_second": []}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_dict(self) -> None:
        """{} yields None."""
        run = parse_run(self._make_data({"tokens_per_second": {}}), "task1", 1)
        assert run is not None and run.tokens_per_second is None

    def test_speed_huge_int(self) -> None:
        """10**400 yields None without raising."""
        run = parse_run(self._make_data({"tokens_per_second": 10**400}), "task1", 1)
        assert run is not None and run.tokens_per_second is None


# --- read_run from file tests ---


class TestReadRunSpeed:
    """tokens_per_second through read_run from a file on disk."""

    def test_file_with_nan(self, tmp_path: Path) -> None:
        """A file holding NaN as tokens_per_second parses as None."""
        task_id = "task1"
        attempt = 1
        runs_dir = tmp_path / "runs" / task_id
        runs_dir.mkdir(parents=True)
        data: dict[str, Any] = {
            "version": 1,
            "id": task_id,
            "attempt": attempt,
            "running": False,
            "updated": "2026-01-01T00:00:00+00:00",
            "started": "2026-01-01T00:00:00+00:00",
            "step_limit": 100,
            "route": "local",
            "model": "m",
            "steps": [],
            "tokens_per_second": float("nan"),
        }
        (runs_dir / f"{attempt}.json").write_text(json.dumps(data))
        run = read_run(tmp_path, task_id, attempt)
        assert run is not None and run.tokens_per_second is None

    def test_file_with_valid_speed(self, tmp_path: Path) -> None:
        """A file with a valid speed parses correctly."""
        task_id = "task1"
        attempt = 1
        runs_dir = tmp_path / "runs" / task_id
        runs_dir.mkdir(parents=True)
        data: dict[str, Any] = {
            "version": 1,
            "id": task_id,
            "attempt": attempt,
            "running": False,
            "updated": "2026-01-01T00:00:00+00:00",
            "started": "2026-01-01T00:00:00+00:00",
            "step_limit": 100,
            "route": "local",
            "model": "m",
            "steps": [],
            "tokens_per_second": 42.0,
        }
        (runs_dir / f"{attempt}.json").write_text(json.dumps(data))
        run = read_run(tmp_path, task_id, attempt)
        assert run is not None and run.tokens_per_second == 42.0
