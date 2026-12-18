"""Tests for the brake function in merge_policy (task mp1-brake)."""

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "merge_policy.py"
_SPEC = importlib.util.spec_from_file_location("merge_policy_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
mp = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = mp
_SPEC.loader.exec_module(mp)

MergeRecord = mp.MergeRecord
brake = mp.brake


def rec(
    sha: str,
    risk: str = "R1",
    tapped: bool = False,
    reverted: bool = False,
    escape: bool = False,
) -> MergeRecord:
    """Build a MergeRecord with item='i'."""
    return MergeRecord(
        sha=sha,
        item="i",
        risk=risk,
        owner_tapped=tapped,
        reverted=reverted,
        escape=escape,
    )


good = [True] * 30


def test_brake_not_enough_seeded():
    """1. Fewer than SEEDED_MIN_SAMPLES seeded results."""
    braked, reason = brake([], [True] * 9)
    assert braked is True
    assert reason == "reviewer not yet measured"


def test_brake_seeded_rate_too_low():
    """2. The share of True in the last SEEDED_WINDOW seeded results is below SEEDED_MIN_RATE."""
    # 20 of 30 True -> 0.667 < 0.70
    braked, reason = brake([], [True] * 20 + [False] * 10)
    assert braked is True
    assert reason == "reviewer caught 20 of 30 seeded defects"

    # 35 elements, last 30 are all True -> 30/30 = 1.0 >= 0.70
    braked, reason = brake([], [False] * 5 + [True] * 30)
    assert braked is False
    assert reason == ""


def test_brake_clean_r1_history():
    """3. Clean R1 history with good seeded results."""
    history = [rec(f"sha{i:03d}", tapped=True) for i in range(20)]
    braked, reason = brake(history, good)
    assert braked is False
    assert reason == ""


def test_brake_reverted_r1_9_tapped():
    """4a. A reverted R1 followed by 9 tapped clean R1 -> braked."""
    history = [rec("abcdef123", reverted=True)] + [
        rec(f"sha{i:03d}", tapped=True) for i in range(9)
    ]
    braked, reason = brake(history, good)
    assert braked is True
    assert reason == "R1 abcdef1 was reverted"


def test_brake_reverted_r1_10_tapped():
    """4b. A reverted R1 followed by 10 tapped clean R1 -> not braked."""
    history = [rec("abcdef123", reverted=True)] + [
        rec(f"sha{i:03d}", tapped=True) for i in range(10)
    ]
    braked, reason = brake(history, good)
    assert braked is False
    assert reason == ""


def test_brake_escape_r1_not_tapped():
    """5. An escape R1 followed by 10 clean records that are NOT tapped -> still braked."""
    history = [rec("abcdef123", escape=True)] + [rec(f"sha{i:03d}") for i in range(10)]
    braked, reason = brake(history, good)
    assert braked is True
    assert reason == "R1 abcdef1 let a bug through"


def test_brake_reverted_and_escape_same_record():
    """6. Reverted and escape on the same record -> the 'was reverted' reason."""
    history = [rec("abcdef123", reverted=True, escape=True)] + [
        rec(f"sha{i:03d}", tapped=True) for i in range(9)
    ]
    braked, reason = brake(history, good)
    assert braked is True
    assert reason == "R1 abcdef1 was reverted"


def test_brake_bad_r1_outside_window():
    """7. A bad R1 record older than the last 20 R1 records -> not braked."""
    # 21 R1 records, the first one is bad, rest are clean
    history = [rec("abcdef123", reverted=True)] + [
        rec(f"sha{i:03d}", tapped=True) for i in range(21)
    ]
    braked, reason = brake(history, good)
    assert braked is False
    assert reason == ""


def test_brake_bad_r0_never_brakes():
    """8. Bad R0 records never brake."""
    history = [rec("abcdef123", risk="R0", reverted=True)] + [
        rec(f"sha{i:03d}", risk="R0", tapped=True) for i in range(20)
    ]
    braked, reason = brake(history, good)
    assert braked is False
    assert reason == ""


def test_brake_two_bad_records_latest_wins():
    """9. Two bad records: reason names the latest one."""
    history = [
        rec("bad1", reverted=True),
        rec("bad2", escape=True),
    ] + [rec(f"sha{i:03d}", tapped=True) for i in range(9)]
    braked, reason = brake(history, good)
    assert braked is True
    assert reason == "R1 bad2 let a bug through"


def test_brake_rate_exactly_at_threshold_is_not_braked():
    """21 of 30 is exactly SEEDED_MIN_RATE, which is not below it."""
    assert brake([], [True] * 21 + [False] * 9) == (False, "")


def test_brake_older_bad_outside_window_newer_inside():
    """Only the latest bad record decides, even when an older one is outside the window."""
    old = [rec("old0001", reverted=True)] + [rec(f"o{i:03d}", tapped=True) for i in range(25)]
    new = [rec("new0001", escape=True)] + [rec(f"n{i:03d}", tapped=True) for i in range(3)]
    assert brake(old + new, good) == (True, "R1 new0001 let a bug through")


def test_brake_equal_records_use_latest_position():
    """Equal records are told apart by position: a later copy of the bad record counts."""
    bad = rec("abcdef123", reverted=True)
    clean = [rec(f"sha{i:03d}", tapped=True) for i in range(10)]
    braked, reason = brake([bad, *clean, bad], good)
    assert braked is True
    assert reason == "R1 abcdef1 was reverted"


def test_brake_exactly_min_samples_is_measured():
    """SEEDED_MIN_SAMPLES results, all caught, are enough to measure the reviewer."""
    assert brake([], [True] * 10) == (False, "")
