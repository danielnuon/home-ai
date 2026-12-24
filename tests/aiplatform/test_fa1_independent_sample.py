"""Offline tests for audit_sample: independent 1-in-5 sampling from merged ids."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import importlib

audit_sample = importlib.import_module("audit_sample").audit_sample


def test_empty_input():
    """Empty merged stream yields empty result."""
    assert audit_sample([], set()) == []


def test_four_ids():
    """Four distinct ids: no fifth, so empty result."""
    ids = ["a", "b", "c", "d"]
    assert audit_sample(ids, set()) == []


def test_five_ids():
    """Five distinct ids: the fifth is selected."""
    ids = ["a", "b", "c", "d", "e"]
    assert audit_sample(ids, set()) == ["e"]


def test_duplicates_across_boundaries():
    """Duplicate ids are ignored; sampling still works on distinct count."""
    ids = ["a", "b", "c", "d", "a", "e", "f", "g", "h", "i"]
    assert audit_sample(ids, set()) == ["e"]


def test_one_shot_iterable():
    """Generator input works correctly."""
    ids = ("x" + str(i) for i in range(10))
    assert audit_sample(ids, set()) == ["x4", "x9"]


def test_unrelated_ids_in_already_sent():
    """Ids in already_sent that are not in merged are ignored."""
    ids = ["a", "b", "c", "d", "e"]
    already_sent = {"z", "y"}
    assert audit_sample(ids, already_sent) == ["e"]


def test_replay_same_full_history_plus_tail():
    """Replaying history then appending a tail keeps past selections stable."""
    history = [f"id{i}" for i in range(1, 16)]
    tail = [f"id{i}" for i in range(16, 21)]
    past = audit_sample(history, set())
    full = audit_sample(history + tail, set())
    assert past == full[: len(past)]
    assert full == [*past, "id20"]


def test_blank_id_raises_value_error():
    """Blank id in merged stream raises ValueError."""
    with pytest.raises(ValueError):
        audit_sample(["a", "", "c"], set())


def test_blank_id_raises_value_error_whitespace():
    """Whitespace-only id in merged stream raises ValueError."""
    with pytest.raises(ValueError):
        audit_sample(["a", "   ", "c"], set())


def test_already_sent_filters_without_shifting():
    """Already-sent ids are omitted but do not shift later picks."""
    ids = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
    already_sent = {"e"}
    result = audit_sample(ids, already_sent)
    assert result == ["j"]


def test_all_sent():
    """All sampled ids already sent yields empty result."""
    ids = ["a", "b", "c", "d", "e"]
    already_sent = {"e"}
    assert audit_sample(ids, already_sent) == []
