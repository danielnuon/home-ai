"""Tests for describe_bytes."""

from aiplatform.operations.prune import describe_bytes


def test_zero_gives_0_b():
    """0 gives '0 B'."""
    assert describe_bytes(0) == "0 B"


def test_1023_gives_1023_b():
    """1023 gives '1023 B'."""
    assert describe_bytes(1023) == "1023 B"


def test_1024_gives_1_0_kb():
    """1024 gives '1.0 KB'."""
    assert describe_bytes(1024) == "1.0 KB"


def test_1536_gives_1_5_kb():
    """1536 gives '1.5 KB'."""
    assert describe_bytes(1536) == "1.5 KB"


def test_1024_pow_2_gives_1_0_mb():
    """1024**2 gives '1.0 MB'."""
    assert describe_bytes(1024**2) == "1.0 MB"


def test_1024_pow_3_gives_1_0_gb():
    """1024**3 gives '1.0 GB'."""
    assert describe_bytes(1024**3) == "1.0 GB"


def test_1024_pow_4_gives_1024_0_gb():
    """1024**4 gives '1024.0 GB': GB is the largest unit."""
    assert describe_bytes(1024**4) == "1024.0 GB"
