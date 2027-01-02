"""Tests for _ratios_ok rejecting bool and non-numeric measurements.

Pure, offline and advisory. No files read or written, no calls to
services, no changes to the live queue, no automatic setting changes.
"""

import importlib
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
slot_report = importlib.import_module("slot_report")
from slot_summary import Summary  # noqa: E402


def _make_reference() -> Summary:
    """Build the reference Summary used twice in tests."""
    start = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    end = datetime(2026, 1, 1, 1, 0, 0, tzinfo=UTC)
    return Summary(
        n=4,
        start=start,
        end=end,
        comparable=True,
        completed=30,
        accepted=28,
        first=27,
        hourly=28.0,
        median=30.0,
        proxy=100.0,
        mix={"R1": (30, 27)},
        memory="ok",
        chat="ok",
    )


def _make_trial(reference: Summary) -> Summary:
    """Build a trial Summary derived from reference with n=5."""
    one_hour = timedelta(hours=1)
    return replace(
        reference,
        n=5,
        start=reference.end,
        end=reference.end + one_hour,
        proxy=125,
        hourly=35,
    )


def test_valid_ratios_pass() -> None:
    """Valid proxy and hourly values produce a pass verdict."""
    reference = _make_reference()
    trial = _make_trial(reference)
    result = slot_report.compare_step(reference, reference, trial, matched=True)
    assert result == "pass"


def test_bool_proxy_on_previous_rejected() -> None:
    """True proxy on previous is rejected as non-numeric."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_previous = replace(reference, proxy=True)
    result = slot_report.compare_step(reference, bad_previous, trial, matched=True)
    assert result == "more-data"


def test_bool_proxy_on_trial_rejected() -> None:
    """True proxy on trial is rejected as non-numeric."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_trial = replace(trial, proxy=True)
    result = slot_report.compare_step(reference, reference, bad_trial, matched=True)
    assert result == "more-data"


def test_bool_hourly_on_previous_rejected() -> None:
    """True hourly on previous is rejected as non-numeric."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_previous = replace(reference, hourly=True)
    result = slot_report.compare_step(reference, bad_previous, trial, matched=True)
    assert result == "more-data"


def test_bool_hourly_on_trial_rejected() -> None:
    """True hourly on trial is rejected as non-numeric."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_trial = replace(trial, hourly=True)
    result = slot_report.compare_step(reference, reference, bad_trial, matched=True)
    assert result == "more-data"


def test_false_proxy_on_previous_rejected() -> None:
    """False proxy on previous is rejected as non-numeric."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_previous = replace(reference, proxy=False)
    result = slot_report.compare_step(reference, bad_previous, trial, matched=True)
    assert result == "more-data"


def test_false_hourly_on_trial_rejected() -> None:
    """False hourly on trial is rejected as non-numeric."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_trial = replace(trial, hourly=False)
    result = slot_report.compare_step(reference, reference, bad_trial, matched=True)
    assert result == "more-data"


def test_string_proxy_rejected() -> None:
    """String proxy on trial is rejected as non-numeric."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_trial = Summary(
        n=trial.n,
        start=trial.start,
        end=trial.end,
        comparable=trial.comparable,
        completed=trial.completed,
        accepted=trial.accepted,
        first=trial.first,
        hourly=trial.hourly,
        median=trial.median,
        proxy=cast(float, "12"),
        mix=trial.mix,
        memory=trial.memory,
        chat=trial.chat,
    )
    result = slot_report.compare_step(reference, reference, bad_trial, matched=True)
    assert result == "more-data"


def test_string_hourly_rejected() -> None:
    """String hourly on previous is rejected as non-numeric."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_previous = Summary(
        n=reference.n,
        start=reference.start,
        end=reference.end,
        comparable=reference.comparable,
        completed=reference.completed,
        accepted=reference.accepted,
        first=reference.first,
        hourly=cast(float, "12"),
        median=reference.median,
        proxy=reference.proxy,
        mix=reference.mix,
        memory=reference.memory,
        chat=reference.chat,
    )
    result = slot_report.compare_step(reference, bad_previous, trial, matched=True)
    assert result == "more-data"


def test_huge_proxy_rejected() -> None:
    """Huge proxy value (10**400) is rejected as non-finite."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_trial = replace(trial, proxy=10**400)
    result = slot_report.compare_step(reference, reference, bad_trial, matched=True)
    assert result == "more-data"


def test_huge_hourly_rejected() -> None:
    """Huge hourly value (10**400) is rejected as non-finite."""
    reference = _make_reference()
    trial = _make_trial(reference)
    bad_previous = replace(reference, hourly=10**400)
    result = slot_report.compare_step(reference, bad_previous, trial, matched=True)
    assert result == "more-data"
