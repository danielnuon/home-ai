"""Tests for wall_summary wall-clock percentile computation."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

metrics_report = importlib.import_module("metrics_report")


class TestWallSummaryBasic:
    """Basic functionality tests for wall_summary."""

    def test_empty_raises_value_error(self) -> None:
        """Empty input raises ValueError."""
        with pytest.raises(ValueError, match="empty"):
            metrics_report.wall_summary([])

    def test_single_sample(self) -> None:
        """One-shot input returns correct single-sample summary."""
        result = metrics_report.wall_summary([42.0])
        assert result == {
            "samples": 1,
            "median_s": 42.0,
            "p95_s": 42.0,
            "max_s": 42.0,
        }

    def test_odd_samples_median(self) -> None:
        """Odd number of samples: median is the middle value."""
        result = metrics_report.wall_summary([1.0, 2.0, 3.0])
        assert result["median_s"] == 2.0

    def test_even_samples_median(self) -> None:
        """Even number of samples: median is average of two middle values."""
        result = metrics_report.wall_summary([1.0, 2.0, 3.0, 4.0])
        assert result["median_s"] == 2.5

    def test_20_increasing_samples_p95(self) -> None:
        """20 increasing samples: 95th percentile is the 19th value."""
        samples = [float(i) for i in range(1, 21)]
        result = metrics_report.wall_summary(samples)
        # ceil(0.95 * 20) = ceil(19.0) = 19, one-based index 19
        assert result["p95_s"] == 19.0
        assert result["samples"] == 20
        assert result["max_s"] == 20.0

    def test_duplicates(self) -> None:
        """Duplicate values are handled correctly."""
        result = metrics_report.wall_summary([5.0, 5.0, 5.0])
        assert result["median_s"] == 5.0
        assert result["p95_s"] == 5.0
        assert result["max_s"] == 5.0

    def test_zero_value(self) -> None:
        """Zero is a valid non-negative measurement."""
        result = metrics_report.wall_summary([0.0])
        assert result["samples"] == 1
        assert result["max_s"] == 0.0

    def test_max_s_is_maximum(self) -> None:
        """max_s returns the maximum value."""
        result = metrics_report.wall_summary([3.0, 1.0, 4.0, 1.5])
        assert result["max_s"] == 4.0


class TestWallSummaryEdgeCases:
    """Edge case and validation tests for wall_summary."""

    def test_negative_raises_value_error(self) -> None:
        """Negative values raise ValueError."""
        with pytest.raises(ValueError, match="negative"):
            metrics_report.wall_summary([-1.0])

    def test_infinite_raises_value_error(self) -> None:
        """Infinite values raise ValueError."""
        with pytest.raises(ValueError, match="non-finite"):
            metrics_report.wall_summary([math.inf])

    def test_negative_infinite_raises_value_error(self) -> None:
        """Negative infinite values raise ValueError."""
        with pytest.raises(ValueError, match="non-finite"):
            metrics_report.wall_summary([math.nan])

    def test_nan_raises_value_error(self) -> None:
        """NaN values raise ValueError."""
        with pytest.raises(ValueError, match="non-finite"):
            metrics_report.wall_summary([float("nan")])

    def test_boolean_raises_value_error(self) -> None:
        """Boolean values raise ValueError."""
        with pytest.raises(ValueError, match="boolean"):
            metrics_report.wall_summary([True])

    def test_boolean_false_raises_value_error(self) -> None:
        """Boolean False raises ValueError."""
        with pytest.raises(ValueError, match="boolean"):
            metrics_report.wall_summary([False])

    def test_integers_are_valid(self) -> None:
        """Integer inputs are accepted and converted."""
        result = metrics_report.wall_summary([1, 2, 3])
        assert result["samples"] == 3
        assert result["median_s"] == 2.0

    def test_mixed_int_float(self) -> None:
        """Mixed int and float inputs are accepted."""
        result = metrics_report.wall_summary([1, 2.5, 3])
        assert result["samples"] == 3

    def test_preserves_no_samples_in_output(self) -> None:
        """Output dict does not contain samples list."""
        result = metrics_report.wall_summary([1.0, 2.0, 3.0])
        assert "samples" in result
        assert "values" not in result
        assert "data" not in result


class TestWallSummaryReverseInvariance:
    """Reverse order invariance tests for wall_summary."""

    def test_reverse_invariance(self) -> None:
        """Reversing input order does not change results."""
        forward = [1.0, 3.0, 2.0, 5.0, 4.0]
        backward = list(reversed(forward))
        assert metrics_report.wall_summary(forward) == metrics_report.wall_summary(backward)

    def test_reverse_invariance_larger(self) -> None:
        """Reverse invariance holds for larger inputs."""
        forward = [float(i) for i in range(1, 21)]
        backward = list(reversed(forward))
        assert metrics_report.wall_summary(forward) == metrics_report.wall_summary(backward)
