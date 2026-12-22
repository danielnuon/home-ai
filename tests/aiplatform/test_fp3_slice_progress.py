"""Tests for work_progress.slice_stage — offline milestone folding."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
work_progress = __import__("importlib").import_module("work_progress")


def test_full_sequence() -> None:
    """Generator through the full sequence reaches done."""
    events = [
        "interface_merged",
        "tests_red",
        "code_ready",
        "checks_passed",
        "review_approved",
        "merged",
        "installed",
        "validated",
    ]
    assert work_progress.slice_stage(events) == "done"


def test_empty_events() -> None:
    """Empty input stays at interface."""
    assert work_progress.slice_stage([]) == "interface"


def test_prefixes() -> None:
    """Each prefix stops at the expected stage."""
    prefixes = [
        ([], "interface"),
        (["interface_merged"], "tests"),
        (["interface_merged", "tests_red"], "code"),
        (["interface_merged", "tests_red", "code_ready"], "verify"),
        (["interface_merged", "tests_red", "code_ready", "checks_passed"], "review"),
        (
            ["interface_merged", "tests_red", "code_ready", "checks_passed", "review_approved"],
            "integrate",
        ),
        (
            [
                "interface_merged",
                "tests_red",
                "code_ready",
                "checks_passed",
                "review_approved",
                "merged",
            ],
            "install",
        ),
        (
            [
                "interface_merged",
                "tests_red",
                "code_ready",
                "checks_passed",
                "review_approved",
                "merged",
                "installed",
            ],
            "validate",
        ),
    ]
    for events, expected in prefixes:
        assert work_progress.slice_stage(events) == expected


def test_two_consecutive_rework_rounds() -> None:
    """Two consecutive rework rounds: review→code→review→code."""
    events = [
        "interface_merged",
        "tests_red",
        "code_ready",
        "checks_passed",
        "review_changes",
        "code_ready",
        "checks_passed",
        "review_changes",
        "code_ready",
        "checks_passed",
        "review_approved",
        "merged",
        "installed",
        "validated",
    ]
    assert work_progress.slice_stage(events) == "done"


def test_early_event() -> None:
    """An event out of order raises ValueError."""
    with pytest.raises(ValueError):
        work_progress.slice_stage(["code_ready"])


def test_duplicate_event() -> None:
    """A repeated event raises ValueError."""
    with pytest.raises(ValueError):
        work_progress.slice_stage(["interface_merged", "interface_merged"])


def test_parked_during_verify() -> None:
    """Parked event at verify stage transitions to parked."""
    events = [
        "interface_merged",
        "tests_red",
        "code_ready",
        "parked",
    ]
    assert work_progress.slice_stage(events) == "parked"


def test_extra_events_after_park() -> None:
    """Events after parked raise ValueError."""
    with pytest.raises(ValueError):
        work_progress.slice_stage(["interface_merged", "parked", "tests_red"])


def test_extra_events_after_done() -> None:
    """Events after done raise ValueError."""
    with pytest.raises(ValueError):
        work_progress.slice_stage(
            [
                "interface_merged",
                "tests_red",
                "code_ready",
                "checks_passed",
                "review_approved",
                "merged",
                "installed",
                "validated",
                "interface_merged",
            ]
        )


def test_unknown_event() -> None:
    """An unknown event raises ValueError."""
    with pytest.raises(ValueError):
        work_progress.slice_stage(["interface_merged", "bogus_event"])


def test_review_changes_not_at_review() -> None:
    """review_changes at a stage other than review raises ValueError."""
    with pytest.raises(ValueError):
        work_progress.slice_stage(["interface_merged", "review_changes"])


def test_parked_at_done() -> None:
    """Parked at done stage raises ValueError."""
    with pytest.raises(ValueError):
        work_progress.slice_stage(
            [
                "interface_merged",
                "tests_red",
                "code_ready",
                "checks_passed",
                "review_approved",
                "merged",
                "installed",
                "validated",
                "parked",
            ]
        )


def test_rework_cannot_skip_verification() -> None:
    """A rework round must go through verify again; skipping raises."""
    with pytest.raises(ValueError):
        work_progress.slice_stage(
            [
                "interface_merged",
                "tests_red",
                "code_ready",
                "checks_passed",
                "review_changes",
                "review_approved",
            ]
        )
