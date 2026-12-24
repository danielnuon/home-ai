"""Offline tests for audit_sample.feedback: group findings by destination."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

audit_sample = importlib.import_module("audit_sample").feedback


def test_empty_input():
    """Empty input returns all empty lists."""
    result = audit_sample([])
    assert result == {
        "lessons": [],
        "edges": [],
        "slop": [],
        "seeds": [],
        "blocking": [],
    }


def test_single_advisory():
    """One advisory finding goes to its destination only."""
    rows = [("f1", "advisory", "lessons")]
    result = audit_sample(rows)
    assert result["lessons"] == ["f1"]
    assert result["blocking"] == []


def test_single_blocking():
    """One blocking finding goes to its destination and blocking."""
    rows = [("f1", "blocking", "edges")]
    result = audit_sample(rows)
    assert result["edges"] == ["f1"]
    assert result["blocking"] == ["f1"]


def test_mixed_destinations():
    """Findings with different destinations are grouped correctly."""
    rows = [
        ("f1", "advisory", "lessons"),
        ("f2", "blocking", "edges"),
        ("f3", "advisory", "slop"),
        ("f4", "blocking", "seeds"),
    ]
    result = audit_sample(rows)
    assert result["lessons"] == ["f1"]
    assert result["edges"] == ["f2"]
    assert result["slop"] == ["f3"]
    assert result["seeds"] == ["f4"]
    assert result["blocking"] == ["f2", "f4"]


def test_duplicates_preserved_once():
    """Duplicate ids appear only once per list."""
    rows = [
        ("f1", "advisory", "lessons"),
        ("f1", "advisory", "lessons"),
    ]
    result = audit_sample(rows)
    assert result["lessons"] == ["f1"]


def test_one_shot_iterator():
    """Generator input works correctly."""
    rows = (("f" + str(i), "advisory", "lessons") for i in range(3))
    result = audit_sample(rows)
    assert result["lessons"] == ["f0", "f1", "f2"]


def test_blank_id_raises_value_error():
    """Blank id raises ValueError."""
    with pytest.raises(ValueError):
        audit_sample([("", "advisory", "lessons")])


def test_whitespace_id_raises_value_error():
    """Whitespace-only id raises ValueError."""
    with pytest.raises(ValueError):
        audit_sample([("   ", "advisory", "lessons")])


def test_invalid_severity_raises_value_error():
    """Invalid severity raises ValueError."""
    with pytest.raises(ValueError):
        audit_sample([("f1", "critical", "lessons")])


def test_invalid_destination_raises_value_error():
    """Invalid destination raises ValueError."""
    with pytest.raises(ValueError):
        audit_sample([("f1", "advisory", "unknown")])


def test_conflicting_severity_raises_value_error():
    """Same id with different severity raises ValueError."""
    rows = [
        ("f1", "advisory", "lessons"),
        ("f1", "blocking", "edges"),
    ]
    with pytest.raises(ValueError):
        audit_sample(rows)


def test_same_id_same_severity_multiple_destinations():
    """Same id with same severity in multiple destinations is allowed."""
    rows = [
        ("f1", "advisory", "lessons"),
        ("f1", "advisory", "edges"),
    ]
    result = audit_sample(rows)
    assert result["lessons"] == ["f1"]
    assert result["edges"] == ["f1"]
    assert result["blocking"] == []


def test_first_seen_order():
    """Ids appear in first-seen order per list."""
    rows = [
        ("f3", "advisory", "lessons"),
        ("f1", "advisory", "lessons"),
        ("f2", "advisory", "lessons"),
    ]
    result = audit_sample(rows)
    assert result["lessons"] == ["f3", "f1", "f2"]


def test_blocking_order():
    """Blocking list preserves first-seen order of blocking findings."""
    rows = [
        ("f1", "advisory", "lessons"),
        ("f2", "blocking", "edges"),
        ("f3", "advisory", "slop"),
        ("f4", "blocking", "seeds"),
    ]
    result = audit_sample(rows)
    assert result["blocking"] == ["f2", "f4"]
