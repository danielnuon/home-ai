"""Offline tests for slot_mix.matched_quality.

Pure computation tests covering edge cases from the collections edge-cases catalog.
"""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_mix = importlib.import_module("slot_mix")


def test_baseline_trial_identical() -> None:
    """Identical baseline and trial give the same review fraction."""
    baseline = {"R0": (10, 5), "R1": (10, 5), "R2": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5), "R2": (10, 5)}
    result = slot_mix.matched_quality(baseline, trial)
    assert result is not None
    assert result == (0.5, 0.5)


def test_raw_trial_improves_adjusted_declines() -> None:
    """Raw trial improves but adjusted trial declines."""
    baseline = {"R0": (10, 5), "R1": (10, 5), "R2": (10, 5)}
    trial = {"R0": (1, 1), "R1": (10, 0), "R2": (10, 0)}
    result = slot_mix.matched_quality(baseline, trial)
    assert result is not None
    assert result[0] == pytest.approx(0.5, abs=1e-9)
    assert result[1] == pytest.approx(1 / 3, abs=1e-9)


def test_reversed_risk_counts_identical_fraction() -> None:
    """Identical fractions with reversed risk counts."""
    baseline = {"R0": (10, 5), "R1": (20, 10), "R2": (30, 15)}
    trial = {"R0": (20, 10), "R1": (30, 15), "R2": (10, 5)}
    result = slot_mix.matched_quality(baseline, trial)
    assert result is not None
    # Both have exactly 50% review rate
    assert result[0] == pytest.approx(0.5, abs=1e-9)
    assert result[1] == pytest.approx(0.5, abs=1e-9)


def test_one_risk() -> None:
    """Test with only one risk level."""
    baseline = {"R0": (10, 5)}
    trial = {"R0": (20, 10)}
    result = slot_mix.matched_quality(baseline, trial)
    assert result is not None
    assert result == (0.5, 0.5)


def test_full_three_risks() -> None:
    """Test with all three risks."""
    baseline = {"R0": (10, 5), "R1": (20, 10), "R2": (30, 15)}
    trial = {"R0": (10, 3), "R1": (20, 8), "R2": (30, 20)}
    result = slot_mix.matched_quality(baseline, trial)
    assert result is not None
    assert result[0] == pytest.approx(0.5, abs=1e-9)
    assert result[1] == pytest.approx(31 / 60, abs=1e-9)


def test_unequal_keys() -> None:
    """Unequal keys returns None."""
    baseline = {"R0": (10, 5), "R1": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5), "R2": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None


def test_unknown_risk_key() -> None:
    """Unknown risk key returns None."""
    baseline = {"R3": (10, 5), "R1": (10, 5)}
    trial = {"R3": (10, 5), "R1": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None


def test_zero_first_attempts() -> None:
    """Zero first attempts returns None."""
    baseline = {"R0": (0, 0), "R1": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None


def test_negatives() -> None:
    """Negative values return None."""
    baseline = {"R0": (-1, 0), "R1": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None


def test_too_many_reviews() -> None:
    """Reviews exceeding attempts returns None."""
    baseline = {"R0": (10, 11), "R1": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None


def test_bool_value() -> None:
    """Bool values for counts return None."""
    baseline = {"R0": (True, 5), "R1": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None


def test_missing_value() -> None:
    """Missing value in pair returns None."""
    baseline = {"R0": (10,), "R1": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None


def test_huge_integers() -> None:
    """Huge integers near the max boundary."""
    max_int = 2**63 - 1
    baseline = {"R0": (max_int, max_int // 2), "R1": (max_int, max_int // 2)}
    trial = {"R0": (max_int, max_int // 2), "R1": (max_int, max_int // 2)}
    result = slot_mix.matched_quality(baseline, trial)
    assert result is not None
    assert result[0] == pytest.approx(0.5, abs=1e-9)
    assert result[1] == pytest.approx(0.5, abs=1e-9)


def test_malformed_pair() -> None:
    """Malformed pair (not a tuple) returns None."""
    baseline = {"R0": [10, 5], "R1": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None


def test_empty_baseline() -> None:
    """Empty baseline returns None."""
    assert slot_mix.matched_quality({}, {"R0": (10, 5)}) is None


def test_empty_trial() -> None:
    """Empty trial returns None."""
    assert slot_mix.matched_quality({"R0": (10, 5)}, {}) is None


def test_non_mapping_baseline() -> None:
    """Non-mapping baseline returns None."""
    assert slot_mix.matched_quality([1, 2], {"R0": (10, 5)}) is None


def test_non_mapping_trial() -> None:
    """Non-mapping trial returns None."""
    assert slot_mix.matched_quality({"R0": (10, 5)}, [1, 2]) is None


def test_baseline_improves_trial_declines() -> None:
    """Baseline better than adjusted trial."""
    baseline = {"R0": (10, 8), "R1": (10, 8), "R2": (10, 8)}
    trial = {"R0": (10, 3), "R1": (10, 3), "R2": (10, 3)}
    result = slot_mix.matched_quality(baseline, trial)
    assert result is not None
    assert result[0] == pytest.approx(0.8, abs=1e-9)
    assert result[1] == pytest.approx(0.3, abs=1e-9)


def test_max_int_boundary() -> None:
    """Max int is valid, max+1 is not (if it were a pair)."""
    max_int = 2**63 - 1
    baseline = {"R0": (max_int, 0), "R1": (max_int, 0)}
    trial = {"R0": (max_int, max_int), "R1": (max_int, 0)}
    result = slot_mix.matched_quality(baseline, trial)
    assert result is not None


def test_reviews_exceeds_attempts() -> None:
    """Reviews exceeding attempts returns None."""
    baseline = {"R0": (5, 10), "R1": (10, 5)}
    trial = {"R0": (10, 5), "R1": (10, 5)}
    assert slot_mix.matched_quality(baseline, trial) is None
