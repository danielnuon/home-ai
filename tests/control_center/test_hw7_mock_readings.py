"""Tests for MockStatusAggregator.system hardware field (hw7a-mock-hardware)."""

from datetime import UTC, datetime

from control_center.backends.mock.status import MockStatusAggregator
from control_center.backends.mock.world import MockWorld, build_world
from control_center.events import EventBus


def _make_world(live: bool = False) -> MockWorld:
    """Build a minimal MockWorld for testing."""
    bus = EventBus()

    def clock():
        return datetime(2025, 1, 15, 12, 0, 0, tzinfo=UTC)

    world = build_world(bus, clock, live=live)
    return world


def test_non_live_world_returns_simulated_hardware():
    """A non-live mock world provides a MiniHardware snapshot."""
    world = _make_world(live=False)
    agg = MockStatusAggregator(world)
    result = agg.system()
    hw = result.hardware
    assert hw is not None
    assert hw.simulated is True


def test_non_live_world_sample_time_matches_world():
    """The hardware sampled_at matches the world's sampled_at."""
    world = _make_world(live=False)
    agg = MockStatusAggregator(world)
    result = agg.system()
    assert result.hardware.sampled_at == world.sampled_at


def test_non_live_world_exact_measurements():
    """All hardware measurements match the spec values."""
    world = _make_world(live=False)
    agg = MockStatusAggregator(world)
    result = agg.system()
    hw = result.hardware
    assert hw is not None
    assert hw.simulated is True
    assert hw.core_count == 18
    assert hw.cpu_percent == 27.5
    assert hw.gpu_percent == 42
    assert hw.memory_used_bytes == 36 * 2**30
    assert hw.memory_total_bytes == 64 * 2**30
    assert hw.swap_used_bytes == 320 * 2**20
    assert hw.disk_free_bytes == 120 * 2**30
    assert hw.disk_total_bytes == 460 * 2**30
    assert hw.pressure == "normal"
    assert hw.thermal == "nominal"


def test_live_world_returns_none_hardware():
    """A live world explicitly returns None for hardware."""
    world = _make_world(live=True)
    agg = MockStatusAggregator(world)
    result = agg.system()
    assert result.hardware is None
