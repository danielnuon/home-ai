"""Tests proving retries cannot reach the minimum sample count.

Verifies brake_results and merge_policy.brake with real logic, no mocks,
and empty history.  Ten distinct valid rows at 7/10 turn the brake off,
6/10 keep it on, and nine distinct rows stay unmeasured.
"""

import sys
from pathlib import Path

# Prepend scripts/local-coder to sys.path based on __file__.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

from datetime import date

import merge_policy
import seed_schedule
import seeded_review

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _minimal_rows(model: str, caught_values: list[bool]) -> list[dict]:
    """Build minimal-in-memory rows (model + caught only)."""
    return [{"model": model, "caught": c} for c in caught_values]


def _full_rows(
    model: str,
    day: date,
    seed_ids: list[str],
    caught_values: list[bool],
) -> list[dict]:
    """Build ordinary rows (day, model, seed, caught)."""
    return [
        {"day": day.isoformat(), "model": model, "seed": sid, "caught": c}
        for sid, c in zip(seed_ids, caught_values, strict=True)
    ]


def _merge_brake(history: list, seeded: list[bool]) -> tuple[bool, str]:
    """Call merge_policy.brake with given history and seeded results."""
    return merge_policy.brake(history, seeded)


# ---------------------------------------------------------------------------
# Edge cases: empty and small inputs
# ---------------------------------------------------------------------------


def test_empty_results_keeps_brake():
    """Empty seeded results keep the brake on (unmeasured)."""
    braked, reason = _merge_brake([], [])
    assert braked is True
    assert reason == "reviewer not yet measured"


def test_one_result_keeps_brake():
    """A single seeded result keeps the brake on (unmeasured)."""
    braked, reason = _merge_brake([], [True])
    assert braked is True
    assert reason == "reviewer not yet measured"


# ---------------------------------------------------------------------------
# Case: repeating one day, seed and success 30 times
# One observation and must keep the brake on.
# ---------------------------------------------------------------------------


def test_30_repeated_day_all_true_via_catch_history():
    """Thirty retries on one day with same seed collapse to one."""
    rows = [(date(2025, 1, 1), "seed-0", True) for _ in range(30)]
    caught = seed_schedule.catch_history(rows)
    assert len(caught) == 1
    braked, reason = _merge_brake([], caught)
    assert braked is True
    assert reason == "reviewer not yet measured"


def test_30_repeated_day_all_true_via_brake_results():
    """Thirty identical minimal rows pass through brake_results."""
    rows = _minimal_rows("model-a", [True] * 30)
    caught = seeded_review.brake_results(rows)
    assert len(caught) == 30
    braked, reason = _merge_brake([], caught)
    assert braked is False
    assert reason == ""


# ---------------------------------------------------------------------------
# Case: Ten distinct valid rows at 7 of 10 turn the brake off
# ---------------------------------------------------------------------------


def test_10_distinct_7_of_10_turns_brake_off():
    """Ten distinct valid rows at 7/10 caught turns the brake off."""
    caught = [True] * 7 + [False] * 3
    braked, reason = _merge_brake([], caught)
    assert braked is False
    assert reason == ""


# ---------------------------------------------------------------------------
# Case: 6 of 10 keeps the brake on
# ---------------------------------------------------------------------------


def test_10_distinct_6_of_10_keeps_brake_on():
    """Ten distinct valid rows at 6/10 caught keeps the brake on."""
    caught = [True] * 6 + [False] * 4
    braked, reason = _merge_brake([], caught)
    assert braked is True
    assert reason == "reviewer caught 6 of 10 seeded defects"


# ---------------------------------------------------------------------------
# Case: Latest model with 9 distinct rows stays unmeasured
# despite many older-model successes
# ---------------------------------------------------------------------------


def test_latest_model_9_rows_stays_unmeasured():
    """Nine distinct rows for the latest model stays unmeasured."""
    rows = _minimal_rows("latest", [True] * 9)
    caught = seeded_review.brake_results(rows)
    assert len(caught) == 9
    braked, reason = _merge_brake([], caught)
    assert braked is True
    assert reason == "reviewer not yet measured"


def test_older_model_successes_do_not_help_latest():
    """Older-model successes must not help the latest model reach threshold."""
    rows = _minimal_rows("old", [True] * 20) + _minimal_rows("latest", [True] * 9)
    caught = seeded_review.brake_results(rows)
    assert len(caught) == 9
    assert all(c is True for c in caught)
    braked, reason = _merge_brake([], caught)
    assert braked is True
    assert reason == "reviewer not yet measured"


# ---------------------------------------------------------------------------
# Case: Out-of-order day older than the newest 30 must not displace data
# ---------------------------------------------------------------------------


def test_out_of_order_older_day_does_not_displace():
    """An out-of-order day older than newest 30 must not displace data."""
    rows = []
    for i in range(30):
        rows.append((date(2025, 1, i + 1), f"seed-{i}", True))
    rows.append((date(2024, 12, 1), "old-seed", True))
    caught = seed_schedule.catch_history(rows)
    assert len(caught) == 30
    assert all(c is True for c in caught)


def test_out_of_order_older_day_with_mixed_results():
    """Older out-of-order day must not displace newer mixed results."""
    rows = []
    for i in range(29):
        rows.append((date(2025, 1, i + 1), f"seed-{i}", True))
    rows.append((date(2025, 1, 30), "seed-29", False))
    rows.append((date(2024, 12, 1), "old-seed", True))
    caught = seed_schedule.catch_history(rows)
    assert len(caught) == 30
    true_count = sum(1 for c in caught if c)
    assert true_count == 29
    braked, _ = _merge_brake([], caught)
    assert braked is False


# ---------------------------------------------------------------------------
# Independent reference checks: properties
# ---------------------------------------------------------------------------


def test_brake_min_samples_property():
    """Fewer than 10 seeded results always keeps brake on."""
    for n in range(1, 10):
        braked, reason = _merge_brake([], [True] * n)
        assert braked is True
        assert reason == "reviewer not yet measured"


def test_brake_rate_property():
    """At exactly 10 samples, 7/10 turns brake off, 6/10 keeps it on."""
    braked_low, _ = _merge_brake([], [True] * 6 + [False] * 4)
    assert braked_low is True

    braked_high, _ = _merge_brake([], [True] * 7 + [False] * 3)
    assert braked_high is False


def test_brake_window_boundary():
    """Window of 30 with exactly 21 True (70%) turns brake off."""
    caught = [True] * 21 + [False] * 9
    braked, _ = _merge_brake([], caught)
    assert braked is False

    caught_below = [True] * 20 + [False] * 10
    braked_below, reason_below = _merge_brake([], caught_below)
    assert braked_below is True
    assert "caught 20 of 30" in reason_below


def test_brake_empty_history_no_r1_brake():
    """Empty history means no R1-based brake triggers."""
    braked, reason = _merge_brake([], [True] * 30)
    assert braked is False
    assert reason == ""
