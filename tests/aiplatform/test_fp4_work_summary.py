"""Tests for work_summary: counting confirmed slice milestones."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
work_progress = __import__("importlib").import_module("work_progress")

work_summary = work_progress.work_summary
slice_stage = work_progress.slice_stage

_ALL_STAGES = [
    "interface",
    "tests",
    "code",
    "verify",
    "review",
    "integrate",
    "install",
    "validate",
    "done",
    "parked",
]


def _full_histories() -> list[tuple[str, list[str]]]:
    """Return a complete event sequence that reaches *done*."""
    return [
        "interface_merged",
        "tests_red",
        "code_ready",
        "checks_passed",
        "review_approved",
        "merged",
        "installed",
        "validated",
    ]


# -- empty --


def test_empty_histories() -> None:
    """Empty input returns all zeros and total 0."""
    result = work_summary([])
    assert result["total"] == 0
    for stage in _ALL_STAGES:
        assert result[stage] == 0


# -- mixed stages --


def test_mixed_stages() -> None:
    """Slices ending in different stages are counted correctly."""
    histories: list[tuple[str, list[str]]] = [
        ("s1", ["interface_merged"]),
        ("s2", ["interface_merged", "tests_red"]),
        ("s3", _full_histories()),
    ]
    result = work_summary(histories)
    assert result["total"] == 3
    assert result["tests"] == 1
    assert result["code"] == 1
    assert result["done"] == 1
    for stage in _ALL_STAGES:
        if stage not in ("tests", "code", "done"):
            assert result[stage] == 0


# -- duplicate slice id --


def test_duplicate_slice_id() -> None:
    """Duplicate slice ids raise ValueError."""
    histories: list[tuple[str, list[str]]] = [
        ("s1", []),
        ("s1", []),
    ]
    with pytest.raises(ValueError, match="duplicate"):
        work_summary(histories)


# -- blank slice id --


def test_blank_slice_id() -> None:
    """Blank slice id raises ValueError."""
    histories: list[tuple[str, list[str]]] = [
        ("", []),
    ]
    with pytest.raises(ValueError, match="blank"):
        work_summary(histories)


# -- one-pass outer and inner iterators --


def test_one_pass_iterators() -> None:
    """Generator inputs are consumed in a single pass."""

    def outer_gen():
        yield ("s1", ["interface_merged"])
        yield ("s2", [])

    result = work_summary(outer_gen())
    assert result["total"] == 2
    assert result["interface"] == 1
    assert result["tests"] == 1


# -- malformed event in the last row --


def test_malformed_event_last_row() -> None:
    """An invalid event in the last row propagates ValueError."""
    histories: list[tuple[str, list[str]]] = [
        ("s1", []),
        ("s2", ["bogus_event"]),
    ]
    with pytest.raises(ValueError, match="unknown event"):
        work_summary(histories)


# -- work parked independently --


def test_parked_independently() -> None:
    """A slice parked at any stage counts as parked."""
    histories: list[tuple[str, list[str]]] = [
        ("s1", ["interface_merged", "parked"]),
        ("s2", ["parked"]),
    ]
    result = work_summary(histories)
    assert result["total"] == 2
    assert result["parked"] == 2


# -- another slice validated --


def test_another_slice_validated() -> None:
    """A slice that reaches *validate* stage is counted there."""
    histories: list[tuple[str, list[str]]] = [
        (
            "s1",
            [
                "interface_merged",
                "tests_red",
                "code_ready",
                "checks_passed",
                "review_approved",
                "merged",
                "installed",
            ],
        ),
    ]
    result = work_summary(histories)
    assert result["total"] == 1
    assert result["validate"] == 1


# -- whitespace-only slice id --


def test_whitespace_slice_id() -> None:
    """Whitespace-only slice id raises ValueError."""

    def gen():
        yield ("s1", ["interface_merged"])
        yield ("   ", [])

    with pytest.raises(ValueError, match="blank"):
        work_summary(gen())
