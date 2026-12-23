"""Tests for limits_ok in scripts/local-coder/heal.py."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))

import heal  # noqa: E402


def _dt(offset_hours: float) -> datetime:
    """Return a timezone-aware datetime offset from now by *offset_hours*."""
    now = datetime.now(UTC)
    return now - timedelta(hours=offset_hours)


def _case(sig: str, offset_hours: float, open: bool = True) -> dict:
    """Build a case dict for *sig* at *offset_hours* before now."""
    return {
        "signature": sig,
        "time": _dt(offset_hours),
        "open": open,
    }


def test_no_cases() -> None:
    """No cases: True."""
    assert heal.limits_ok([], "sig1", datetime.now(UTC)) is True


def test_two_cases_inside_48h() -> None:
    """Two cases for sig inside 48 h: True."""
    now = datetime.now(UTC)
    cases = [
        _case("sig1", 1.0),
        _case("sig1", 2.0),
    ]
    assert heal.limits_ok(cases, "sig1", now) is True


def test_three_cases_inside_48h() -> None:
    """Three cases for sig inside 48 h: False."""
    now = datetime.now(UTC)
    cases = [
        _case("sig1", 1.0),
        _case("sig1", 2.0),
        _case("sig1", 3.0),
    ]
    assert heal.limits_ok(cases, "sig1", now) is False


def test_three_cases_one_exactly_48h() -> None:
    """Three cases for sig, one 48 h old exactly and two newer: True.

    The window is now - time < 48 h, so exactly 48 h is outside.
    """
    now = datetime.now(UTC)
    exactly_48h = now - timedelta(hours=48)
    cases = [
        {"signature": "sig1", "time": exactly_48h, "open": True},
        _case("sig1", 1.0),
        _case("sig1", 2.0),
    ]
    assert heal.limits_ok(cases, "sig1", now) is True


def test_case_dated_after_now() -> None:
    """A case dated after now counts."""
    now = datetime.now(UTC)
    future = now + timedelta(hours=1)
    cases = [
        {"signature": "sig1", "time": future, "open": True},
        _case("sig1", 1.0),
        _case("sig1", 2.0),
    ]
    assert heal.limits_ok(cases, "sig1", now) is False


def test_four_open_other_sigs() -> None:
    """Four open cases for other signatures: True."""
    now = datetime.now(UTC)
    cases = [
        _case("other1", 1.0),
        _case("other2", 1.0),
        _case("other3", 1.0),
        _case("other4", 1.0),
    ]
    assert heal.limits_ok(cases, "sig1", now) is True


def test_five_open_other_sigs() -> None:
    """Five open cases for other signatures: False."""
    now = datetime.now(UTC)
    cases = [
        _case("other1", 1.0),
        _case("other2", 1.0),
        _case("other3", 1.0),
        _case("other4", 1.0),
        _case("other5", 1.0),
    ]
    assert heal.limits_ok(cases, "sig1", now) is False


def test_five_closed_other_sigs() -> None:
    """Five closed ("open": False) ones: True."""
    now = datetime.now(UTC)
    cases = [
        {"signature": "other1", "time": _dt(1.0), "open": False},
        {"signature": "other2", "time": _dt(1.0), "open": False},
        {"signature": "other3", "time": _dt(1.0), "open": False},
        {"signature": "other4", "time": _dt(1.0), "open": False},
        {"signature": "other5", "time": _dt(1.0), "open": False},
    ]
    assert heal.limits_ok(cases, "sig1", now) is True


def test_open_cases_for_sig_do_not_count_toward_max_open() -> None:
    """Open cases for sig itself do not count toward MAX_OPEN (only its attempt count does)."""
    now = datetime.now(UTC)
    cases = [
        _case("sig1", 1.0),
        _case("sig1", 2.0),
        _case("other1", 1.0),
        _case("other2", 1.0),
        _case("other3", 1.0),
        _case("other4", 1.0),
        _case("other5", 1.0),
    ]
    # sig1 has 2 attempts (< MAX_ATTEMPTS), other has 5 open (>= MAX_OPEN)
    assert heal.limits_ok(cases, "sig1", now) is False

    # Now add a 3rd sig1 attempt: should still be False (other open >= MAX_OPEN)
    cases2 = [
        _case("sig1", 1.0),
        _case("sig1", 2.0),
        _case("sig1", 3.0),
        _case("other1", 1.0),
        _case("other2", 1.0),
        _case("other3", 1.0),
        _case("other4", 1.0),
        _case("other5", 1.0),
    ]
    assert heal.limits_ok(cases2, "sig1", now) is False

    # But if other open < MAX_OPEN, sig1 with 3 attempts should be False
    cases3 = [
        _case("sig1", 1.0),
        _case("sig1", 2.0),
        _case("sig1", 3.0),
        _case("other1", 1.0),
        _case("other2", 1.0),
        _case("other3", 1.0),
        _case("other4", 1.0),
    ]
    assert heal.limits_ok(cases3, "sig1", now) is False
