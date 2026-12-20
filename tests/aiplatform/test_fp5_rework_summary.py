"""Tests for review_summary in work_progress (fp5)."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
work_progress = importlib.import_module("work_progress")


def test_empty_histories() -> None:
    """Empty input returns all-zero summary."""
    result = work_progress.review_summary([])
    assert result == {
        "slices": 0,
        "pending": 0,
        "findings_rounds": 0,
        "revised": 0,
        "max_rounds": 0,
        "parked_after_changes": 0,
    }


def test_one_shot_generator() -> None:
    """One-shot generator yields a single slice with no review_changes."""

    def gen() -> tuple[str, list[str]]:
        yield ("s1", ["interface_merged", "tests_red", "code_ready", "checks_passed"])

    result = work_progress.review_summary(gen())
    assert result["slices"] == 1
    assert result["pending"] == 1
    assert result["findings_rounds"] == 0
    assert result["revised"] == 0
    assert result["max_rounds"] == 0
    assert result["parked_after_changes"] == 0


def test_first_pending_review() -> None:
    """Slice that reached review is counted as pending."""
    histories = [
        ("s1", ["interface_merged", "tests_red", "code_ready", "checks_passed"]),
    ]
    result = work_progress.review_summary(histories)
    assert result["pending"] == 1


def test_rework_then_park() -> None:
    """Slice with review_changes then parked."""
    histories = [
        (
            "s1",
            [
                "interface_merged",
                "tests_red",
                "code_ready",
                "checks_passed",
                "review_changes",
                "parked",
            ],
        ),
    ]
    result = work_progress.review_summary(histories)
    assert result["slices"] == 1
    assert result["findings_rounds"] == 1
    assert result["revised"] == 1
    assert result["max_rounds"] == 1
    assert result["parked_after_changes"] == 1


def test_two_changes_then_review() -> None:
    """Slice with two review_changes rounds ending at review."""
    histories = [
        (
            "s1",
            [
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
            ],
        ),
    ]
    result = work_progress.review_summary(histories)
    assert result["slices"] == 1
    assert result["pending"] == 1
    assert result["findings_rounds"] == 2
    assert result["revised"] == 1
    assert result["max_rounds"] == 2


def test_events_out_of_sequence() -> None:
    """Out-of-order events raise ValueError."""
    histories = [("s1", ["tests_red", "interface_merged"])]
    with pytest.raises(ValueError):
        work_progress.review_summary(histories)


def test_duplicate_ids() -> None:
    """Duplicate slice ids raise ValueError."""
    histories = [("s1", ["interface_merged"]), ("s1", ["interface_merged"])]
    with pytest.raises(ValueError):
        work_progress.review_summary(histories)


def test_blank_ids() -> None:
    """Blank slice id raises ValueError."""
    histories = [("", ["interface_merged"])]
    with pytest.raises(ValueError):
        work_progress.review_summary(histories)


def test_no_labels_from_input_ids() -> None:
    """Output dict keys must not contain any input slice ids."""
    histories = [
        ("my_slice_id", ["interface_merged", "tests_red", "code_ready", "checks_passed"]),
    ]
    result = work_progress.review_summary(histories)
    for key in result:
        assert "my_slice_id" not in key


# -- whitespace-only slice id --


def test_whitespace_slice_id() -> None:
    """Whitespace-only slice id raises ValueError."""

    def gen():
        yield ("s1", ["interface_merged", "tests_red", "code_ready", "checks_passed"])
        yield ("   ", [])

    with pytest.raises(ValueError, match="blank"):
        work_progress.review_summary(gen())
