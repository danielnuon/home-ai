"""Tests for cpu_percent and used_bytes measurement properties."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from aiplatform.operations.mini_usage import Ticks, cpu_percent, used_bytes


def _idle_share(previous: Ticks, current: Ticks) -> float | None:
    """Independently compute idle share from two tick samples.

    Returns the fraction of total delta accounted for by the idle counter,
    or None if any counter decreased (backward movement).
    """
    total_delta = 0
    idle_delta = 0
    for i in range(4):
        delta = current[i] - previous[i]
        if delta < 0:
            return None
        total_delta += delta
        if i == 2:  # idle
            idle_delta += delta
    if total_delta == 0:
        return None
    return idle_delta / total_delta * 100


def _busy_from_idle(idle_share: float) -> float:
    """Compute busy percentage from idle share (100 - idle)."""
    return 100.0 - idle_share


# --- Property tests for cpu_percent -----------------------------------------


class TestCpuPercentProperties:
    """Property-based tests for cpu_percent with deterministic inputs."""

    def test_busy_plus_idle_equals_100(self) -> None:
        """Busy percentage plus idle share equals 100 within tolerance."""
        for _ in range(100):
            baseline_user = 100 + _
            baseline_system = 200 + _ * 2
            baseline_idle = 500 + _ * 3
            baseline_nice = 50 + _ * 4

            inc_user = _ % 50
            inc_system = (_ * 3) % 40
            inc_idle = (_ * 7) % 30
            inc_nice = (_ * 11) % 20

            previous: Ticks = (
                baseline_user,
                baseline_system,
                baseline_idle,
                baseline_nice,
            )
            current: Ticks = (
                baseline_user + inc_user,
                baseline_system + inc_system,
                baseline_idle + inc_idle,
                baseline_nice + inc_nice,
            )

            result = cpu_percent(previous, current)
            idle = _idle_share(previous, current)

            if result is not None and idle is not None:
                busy_from_idle = _busy_from_idle(idle)
                assert abs(result - busy_from_idle) <= 0.051

    def test_result_in_0_to_100(self) -> None:
        """cpu_percent result is between 0 and 100 inclusive."""
        for _ in range(100):
            baseline_user = 100 + _
            baseline_system = 200 + _ * 2
            baseline_idle = 500 + _ * 3
            baseline_nice = 50 + _ * 4

            inc_user = _ % 50
            inc_system = (_ * 3) % 40
            inc_idle = (_ * 7) % 30
            inc_nice = (_ * 11) % 20

            previous: Ticks = (
                baseline_user,
                baseline_system,
                baseline_idle,
                baseline_nice,
            )
            current: Ticks = (
                baseline_user + inc_user,
                baseline_system + inc_system,
                baseline_idle + inc_idle,
                baseline_nice + inc_nice,
            )

            result = cpu_percent(previous, current)
            if result is not None:
                assert 0 <= result <= 100

    def test_backward_movement_idle_share_none(self) -> None:
        """Backward movement in any one position yields None idle share."""
        baseline: Ticks = (100, 200, 300, 400)
        for pos in range(4):
            current = list(baseline)
            current[pos] = baseline[pos] - 1
            current = tuple(current)
            assert _idle_share(baseline, current) is None


# --- used_bytes with 4K and 16K ---------------------------------------------


class TestUsedBytes4K16K:
    """Check used_bytes for 4K and 16K against fixed sums with exact boundary."""

    def test_4k_exact_boundary_sum(self) -> None:
        """4K: active+wired+compressed = total_bytes//4096 yields exact total."""
        page_size = 4096
        total_bytes = 4096 * 5  # 20480
        active, wired, compressed = 2, 2, 1  # sum = 5
        assert used_bytes(page_size, active, wired, compressed, total_bytes) == (
            (active + wired + compressed) * page_size
        )

    def test_16k_exact_boundary_sum(self) -> None:
        """16K: active+wired+compressed = total_bytes//16384 yields exact total."""
        page_size = 16384
        total_bytes = 16384 * 3  # 49152
        active, wired, compressed = 1, 1, 1  # sum = 3
        assert used_bytes(page_size, active, wired, compressed, total_bytes) == (
            (active + wired + compressed) * page_size
        )

    def test_4k_one_over_boundary(self) -> None:
        """4K: sum exceeds total_bytes returns None."""
        page_size = 4096
        total_bytes = 4096 * 5  # 20480
        active, wired, compressed = 3, 2, 1  # sum = 6 > 5
        assert used_bytes(page_size, active, wired, compressed, total_bytes) is None

    def test_16k_one_over_boundary(self) -> None:
        """16K: sum exceeds total_bytes returns None."""
        page_size = 16384
        total_bytes = 16384 * 3  # 49152
        active, wired, compressed = 2, 1, 1  # sum = 4 > 3
        assert used_bytes(page_size, active, wired, compressed, total_bytes) is None


# --- Bool rejection in every argument one at a time -------------------------


class TestBoolEveryArgument:
    """Bool in every argument one at a time."""

    def test_bool_page_size(self) -> None:
        """Bool page_size raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(True, 1, 0, 0, 4096)

    def test_bool_active(self) -> None:
        """Bool active raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, True, 0, 0, 4096)

    def test_bool_wired(self) -> None:
        """Bool wired raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, 1, True, 0, 4096)

    def test_bool_compressed(self) -> None:
        """Bool compressed raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, 1, 0, True, 4096)

    def test_bool_total_bytes(self) -> None:
        """Bool total_bytes raises TypeError."""
        with pytest.raises(TypeError):
            used_bytes(4096, 1, 0, 0, True)


# --- Fixed example: nice dominates idle -------------------------------------


class TestNiceDominatesIdle:
    """Fixed example where nice dominates idle."""

    def test_nice_dominates_idle(self) -> None:
        """Nice counter increases far more than idle; busy should be high."""
        prev: Ticks = (0, 0, 100, 0)
        cur: Ticks = (0, 0, 101, 500)
        # busy_delta = 0 + 0 + 500 = 500, total_delta = 0 + 0 + 1 + 500 = 501
        # cpu_percent = round(500/501*100, 1) = 99.8
        result = cpu_percent(prev, cur)
        assert result == 99.8

    def test_nice_dominates_idle_idle_share(self) -> None:
        """Idle share is tiny when nice dominates; busy is near 100."""
        prev: Ticks = (0, 0, 100, 0)
        cur: Ticks = (0, 0, 101, 500)
        idle = _idle_share(prev, cur)
        assert idle is not None
        busy_from_idle = _busy_from_idle(idle)
        result = cpu_percent(prev, cur)
        assert result is not None
        assert abs(result - busy_from_idle) <= 0.051


# --- Temporary file usage for test data -------------------------------------


class TestTempFileUsage:
    """Use temporary paths for test data."""

    def test_temp_file_cpu_data(self) -> None:
        """CPU tick data written to and read from a temp file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write("[[100,200,300,400],[200,300,400,500]]\n")
            path = f.name

        data_path = Path(path)
        _ = data_path.read_text().strip().splitlines()
        prev: Ticks = (100, 200, 300, 400)
        cur: Ticks = (200, 300, 400, 500)
        assert cpu_percent(prev, cur) is not None
        data_path.unlink(missing_ok=True)

    def test_temp_file_memory_data(self) -> None:
        """Memory page data written to and read from a temp file."""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write("4096\n5\n0\n0\n20480\n")
            path = f.name

        data_path = Path(path)
        lines = data_path.read_text().strip().splitlines()
        page_size = int(lines[0])
        total_pages = int(lines[1])
        total_bytes = int(lines[4])
        used = used_bytes(page_size, total_pages, 0, 0, total_bytes)
        assert used == total_pages * page_size
        data_path.unlink(missing_ok=True)
