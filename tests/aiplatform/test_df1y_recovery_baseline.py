"""Tests for recovery_plan.proposal_span: green-anchor verification.

All tests are pure computation with no I/O.  They cover generator inputs,
one and multiple reds, exact ordering and green digest, pending/foreign
and healthy cases, and invalid zero digests.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
recovery_plan = __import__("importlib").import_module("recovery_plan")

# --- helpers ---

_ZERO = "0" * 40
_HEAD = "a" * 40
_C3 = "b" * 40
_C4 = "c" * 40
_GREEN = "d" * 40


def _rec(sha: str, item: str) -> recovery_plan.MergeRecord:
    return recovery_plan.MergeRecord(
        sha=sha,
        item=item,
        risk="low",
        owner_tapped=False,
        reverted=False,
        escape=False,
    )


# --- healthy / pause ---


def test_healthy_returns_empty_green_and_pairs():
    """Healthy history yields (healthy, "", ())."""
    history = [(_HEAD, "", "green")]
    merges: list[recovery_plan.MergeRecord] = []
    result = recovery_plan.proposal_span(history, _HEAD, merges)
    assert result == ("healthy", "", ())


def test_pause_returns_empty_green_and_pairs():
    """Broken chain yields (pause, "", ())."""
    history = [(_HEAD, _C3, "red"), (_C3, "", "red")]
    merges: list[recovery_plan.MergeRecord] = []
    result = recovery_plan.proposal_span(history, _HEAD, merges)
    assert result == ("pause", "", ())


# --- propose: single red, green anchor ---


def test_single_red_green_anchor():
    """One red followed by green returns (propose, green_sha, pairs)."""
    history = [
        (_HEAD, _GREEN, "red"),
        (_GREEN, "", "green"),
    ]
    merges = [_rec(_HEAD, "item-a")]
    action, green_sha, pairs = recovery_plan.proposal_span(history, _HEAD, merges)
    assert action == "propose"
    assert green_sha == _GREEN
    assert pairs == ((_HEAD, "item-a"),)


def test_single_red_green_anchor_zero_digest_refused():
    """Zero digest in green anchor raises ValueError."""
    history = [
        (_HEAD, _ZERO, "red"),
        (_ZERO, "", "green"),
    ]
    merges = [_rec(_HEAD, "item-a")]
    with pytest.raises(ValueError):
        recovery_plan.proposal_span(history, _HEAD, merges)


def test_single_red_zero_digest_in_red_refused():
    """Zero digest in red prefix raises ValueError."""
    history = [
        (_ZERO, _GREEN, "red"),
        (_GREEN, "", "green"),
    ]
    merges = [_rec(_ZERO, "item-a")]
    with pytest.raises(ValueError):
        recovery_plan.proposal_span(history, _ZERO, merges)


# --- propose: multiple reds ---


def test_multiple_reds_green_anchor():
    """Multiple reds followed by green returns correct anchor."""
    history = [
        (_HEAD, _C3, "red"),
        (_C3, _GREEN, "red"),
        (_GREEN, "", "green"),
    ]
    merges = [_rec(_HEAD, "item-a"), _rec(_C3, "item-b")]
    action, green_sha, pairs = recovery_plan.proposal_span(history, _HEAD, merges)
    assert action == "propose"
    assert green_sha == _GREEN
    assert len(pairs) == 2
    assert pairs[0][0] == _HEAD
    assert pairs[1][0] == _C3


# --- edge: generator input ---


def test_generator_input_unchanged():
    """Generator input is materialised once and input rows stay unchanged."""
    rows = [(_HEAD, _GREEN, "red"), (_GREEN, "", "green")]
    list(rows)
    gen = iter(rows)
    merges = [_rec(_HEAD, "item-a")]
    action, green_sha, pairs = recovery_plan.proposal_span(gen, _HEAD, merges)
    assert action == "propose"
    assert green_sha == _GREEN
    assert pairs == ((_HEAD, "item-a"),)


# --- edge: pending in window ---


def test_pending_in_window_returns_pause():
    """Pending state in the red window causes pause."""
    history = [
        (_HEAD, _GREEN, "pending"),
        (_GREEN, "", "green"),
    ]
    merges: list[recovery_plan.MergeRecord] = []
    result = recovery_plan.proposal_span(history, _HEAD, merges)
    assert result == ("pause", "", ())


# --- edge: foreign commit in red prefix ---


def test_foreign_commit_mismatch():
    """Red SHA not in merges causes pause via response."""
    history = [
        (_HEAD, _GREEN, "red"),
        (_GREEN, "", "green"),
    ]
    merges: list[recovery_plan.MergeRecord] = [_rec(_C4, "item-x")]
    result = recovery_plan.proposal_span(history, _HEAD, merges)
    assert result == ("pause", "", ())


# --- edge: red prefix longer than history ---


@pytest.mark.parametrize(
    "rows,red_shas",
    [
        # more red shas than rows
        (
            [(_HEAD, _GREEN, "red")],
            (_HEAD, _C3),
        ),
        # no row after the reds
        (
            [(_HEAD, _GREEN, "red")],
            (_HEAD,),
        ),
        # the next row is "red"
        (
            [(_HEAD, _GREEN, "red"), (_GREEN, "", "red")],
            (_HEAD,),
        ),
        # the next row is _ZERO
        (
            [(_HEAD, _ZERO, "red"), (_ZERO, "", "green")],
            (_HEAD,),
        ),
        # a red sha that is _ZERO
        (
            [(_ZERO, _GREEN, "red"), (_GREEN, "", "green")],
            (_ZERO,),
        ),
        # red shas in another order than the rows
        (
            [(_HEAD, _GREEN, "red"), (_GREEN, "", "green")],
            (_C4,),
        ),
        # the last red row's parent is not the green row's sha
        (
            [(_HEAD, _C4, "red"), (_GREEN, "", "green")],
            (_HEAD,),
        ),
    ],
)
def test_validate_green_anchor_bad_cases(rows, red_shas):
    """_validate_green_anchor raises ValueError for invalid spans."""
    with pytest.raises(ValueError, match=r"^invalid recovery span$"):
        recovery_plan._validate_green_anchor(rows, red_shas)


def test_validate_green_anchor_good_two_reds():
    """Two reds followed by green returns the green sha."""
    rows = [
        (_HEAD, _C3, "red"),
        (_C3, _GREEN, "red"),
        (_GREEN, "", "green"),
    ]
    red_shas = (_HEAD, _C3)
    result = recovery_plan._validate_green_anchor(rows, red_shas)
    assert result == _GREEN


# --- edge: exact ordering check ---


def test_exact_ordering_preserved():
    """Pairs preserve the order from recovery_items."""
    history = [
        (_HEAD, _C3, "red"),
        (_C3, _C4, "red"),
        (_C4, _GREEN, "red"),
        (_GREEN, "", "green"),
    ]
    merges = [
        _rec(_HEAD, "item-1"),
        _rec(_C3, "item-2"),
        _rec(_C4, "item-3"),
    ]
    action, green_sha, pairs = recovery_plan.proposal_span(history, _HEAD, merges)
    assert action == "propose"
    assert green_sha == _GREEN
    assert pairs == ((_HEAD, "item-1"), (_C3, "item-2"), (_C4, "item-3"))


# --- edge: green digest validation ---


def test_green_anchor_not_zero():
    """Green anchor must not be all-zero."""
    history = [
        (_HEAD, _ZERO, "red"),
        (_ZERO, "", "green"),
    ]
    merges = [_rec(_HEAD, "item-a")]
    with pytest.raises(ValueError):
        recovery_plan.proposal_span(history, _HEAD, merges)


# --- edge: input rows unchanged ---


def test_input_rows_unchanged():
    """Materialising history does not mutate the original."""
    rows = [(_HEAD, _GREEN, "red"), (_GREEN, "", "green")]
    original = list(rows)
    recovery_plan.proposal_span(iter(rows), _HEAD, [])
    assert rows == original
