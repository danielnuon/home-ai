"""Test inclusive limits for Apple memory and CPU samples."""

import pytest

from aiplatform.operations.mini_usage import cpu_percent, used_bytes

T = 4_294_967_295
M = 2**53 - 1


def test_max_tick_valid():
    """Exact unsigned maximum 4294967295 is accepted as a tick."""
    assert cpu_percent((T, T, T, T), (T, T, T, T)) is None


def test_over_max_tick_rejected():
    """4294967296 is rejected with a ValueError."""
    with pytest.raises(ValueError) as ctx:
        cpu_percent((T + 1, 0, 0, 0), (T + 1, 0, 0, 0))
    assert "out of 0..4294967295" in str(ctx.value)


@pytest.mark.parametrize(
    "prev,curr,msg",
    [((-1, 0, 0, 0), (100, 0, 0, 0), "previous"), ((100, 0, 0, 0), (99, 0, 0, 0), "current")],
)
def test_decrease_error(prev, curr, msg):
    """Error message mentions 'previous' or 'current' when a counter decreases."""
    with pytest.raises(ValueError) as ctx:
        cpu_percent(prev, curr)
    assert msg in str(ctx.value)


@pytest.mark.parametrize("total", [1, M])
def test_min_max_total_bytes_ok(total):
    """total_bytes=1 and 2**53-1 with zero used pages return 0."""
    assert used_bytes(4096, 0, 0, 0, total) == 0


@pytest.mark.parametrize("name", ["page_size", "active", "wired", "compressed", "total_bytes"])
def test_bool_raises(name):
    """bool for each arg raises TypeError naming the field."""
    with pytest.raises(TypeError) as ctx:
        used_bytes(
            True if name == "page_size" else 4096,
            True if name == "active" else 0,
            True if name == "wired" else 0,
            True if name == "compressed" else 0,
            True if name == "total_bytes" else 1,
        )
    assert name in str(ctx.value)


@pytest.mark.parametrize("name", ["active", "wired", "compressed"])
def test_negative_raises(name):
    """Negative count raises ValueError naming the field."""
    with pytest.raises(ValueError) as ctx:
        used_bytes(
            4096,
            -1 if name == "active" else 0,
            -1 if name == "wired" else 0,
            -1 if name == "compressed" else 0,
            1,
        )
    assert name in str(ctx.value)


@pytest.mark.parametrize("ps,expected", [(4096, 4096), (16384, 16384), (4096, None), (16384, None)])
def test_capacity(ps, expected):
    """Exact capacity returns total_bytes; one too many returns None."""
    assert used_bytes(ps, 1 if expected else 2, 0, 0, ps) == expected


@pytest.mark.parametrize("total", [0, 2**53])
def test_total_bytes_rejected(total):
    """total_bytes=0 and 2**53 are rejected with ValueError."""
    with pytest.raises(ValueError):
        used_bytes(4096, 0, 0, 0, total)
