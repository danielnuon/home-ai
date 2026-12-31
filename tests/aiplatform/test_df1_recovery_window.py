"""Tests for recovery_plan.recovery_items (task df1gt-refuse-recovery).

Uses synthetic inputs and in-memory fakes only.  No subprocesses, networking,
services, credentials, real branches, scheduler or git operations.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

# Prepend scripts/local-coder to sys.path so recovery_plan can import
# main_watch and merge_policy by their bare module names.
_LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(_LOCAL_CODER))

# Load recovery_plan under a unique name.
_SPEC = importlib.util.spec_from_file_location(
    "recovery_plan_under_test",
    _LOCAL_CODER / "recovery_plan.py",
)
assert _SPEC is not None and _SPEC.loader is not None
rp = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rp
_SPEC.loader.exec_module(rp)

# Also load merge_policy and main_watch under their real names so the
# modules imported by recovery_plan resolve correctly.
_mp_spec = importlib.util.spec_from_file_location(
    "merge_policy_under_test",
    _LOCAL_CODER / "merge_policy.py",
)
assert _mp_spec is not None and _mp_spec.loader is not None
_mp = importlib.util.module_from_spec(_mp_spec)
sys.modules["merge_policy"] = _mp
_mp_spec.loader.exec_module(_mp)

_mw_spec = importlib.util.spec_from_file_location(
    "main_watch_under_test",
    _LOCAL_CODER / "main_watch.py",
)
assert _mw_spec is not None and _mw_spec.loader is not None
_mw = importlib.util.module_from_spec(_mw_spec)
sys.modules["main_watch"] = _mw
_mw_spec.loader.exec_module(_mw)

recovery_plan = rp.recovery_plan
MergeRecord = _mp.MergeRecord


def _sha(n: int) -> str:
    """Return a deterministic 40-char lowercase hex SHA from an integer."""
    return format(n, "040x")


def _rec(
    sha: str,
    item: str = "item-a",
    risk: str = "R0",
    owner_tapped: bool = False,
    reverted: bool = False,
    escape: bool = False,
) -> MergeRecord:
    """Build a MergeRecord."""
    return MergeRecord(
        sha=sha,
        item=item,
        risk=risk,
        owner_tapped=owner_tapped,
        reverted=reverted,
        escape=escape,
    )


def _history(
    states: list[str],
    head: str | None = None,
    *,
    parent_chain: bool = True,
) -> tuple[list[tuple[str, str, str]], str]:
    """Build history rows and head from a list of CI states.

    Each element in *states* becomes a commit; the first element is the
    newest (head).  When *parent_chain* is True the first-parent chain
    is linked consecutively.
    """
    rows: list[tuple[str, str, str]] = []
    # Newer commits get higher numbers so the chain links correctly.
    for idx, state in enumerate(states):
        cid = _sha(len(states) - idx)
        if parent_chain:
            parent = "" if idx == len(states) - 1 else _sha(len(states) - idx - 1)
        else:
            parent = ""
        rows.append((cid, parent, state))
    h = rows[0][0] if head is None else head
    return rows, h


# ---------------------------------------------------------------------------
# 1-commit all-red window on top of green baseline
# ---------------------------------------------------------------------------


def test_one_red_commit_on_green_baseline():
    """1-commit all-red window: head is red, parent is green → propose with 1 item."""
    rows, head = _history(["red", "green"])
    sha_red = rows[0][0]
    merges = [_rec(sha_red, item="item-a")]
    action, items = recovery_plan(rows, head, merges)
    assert action == "propose"
    assert len(items) == 1
    assert items[0] == (sha_red, "item-a")


# ---------------------------------------------------------------------------
# 3-commit all-red window on top of green baseline
# ---------------------------------------------------------------------------


def test_three_red_commits_on_green_baseline():
    """3-commit all-red window on green baseline → propose with 3 items."""
    rows, head = _history(["red", "red", "red", "green"])
    shas = [r[0] for r in rows]
    merges = [_rec(s, item=f"item-{i}") for i, s in enumerate(shas)]
    action, items = recovery_plan(rows, head, merges)
    assert action == "propose"
    assert len(items) == 3
    # newest first
    assert items[0][0] == shas[0]
    assert items[1][0] == shas[1]
    assert items[2][0] == shas[2]


# ---------------------------------------------------------------------------
# Exact ordering of sha/item pairs
# ---------------------------------------------------------------------------


def test_exact_ordering_sha_item_pairs():
    """sha/item pairs must follow the response order (newest first)."""
    rows, head = _history(["red", "red", "red", "green"])
    shas = [r[0] for r in rows]
    merges = [
        _rec(shas[0], item="c"),
        _rec(shas[1], item="b"),
        _rec(shas[2], item="a"),
    ]
    action, items = recovery_plan(rows, head, merges)
    assert action == "propose"
    assert items == (
        (shas[0], "c"),
        (shas[1], "b"),
        (shas[2], "a"),
    )


# ---------------------------------------------------------------------------
# Red history lacking a green commit
# ---------------------------------------------------------------------------


def test_red_history_lacking_green_commit():
    """Red history with no green → pause, no proposed commits."""
    rows, head = _history(["red", "red", "red"])
    shas = [r[0] for r in rows]
    merges = [_rec(s, item=f"item-{i}") for i, s in enumerate(shas)]
    action, items = recovery_plan(rows, head, merges)
    assert action == "pause"
    assert items == ()


# ---------------------------------------------------------------------------
# Pending commit in the red window
# ---------------------------------------------------------------------------


def test_pending_commit_in_red_window():
    """Pending commit inside the red window → pause, no proposed commits."""
    rows, head = _history(["red", "pending", "red", "green"])
    shas = [r[0] for r in rows]
    merges = [_rec(s, item=f"item-{i}") for i, s in enumerate(shas[:3])]
    action, items = recovery_plan(rows, head, merges)
    assert action == "pause"
    assert items == ()


# ---------------------------------------------------------------------------
# Head moving (head mismatch)
# ---------------------------------------------------------------------------


def test_head_moving():
    """Head mismatch → pause, no proposed commits."""
    rows, _head = _history(["red", "red", "green"])
    fake_head = _sha(999)
    merges = [_rec(r[0], item=f"item-{i}") for i, r in enumerate(rows[:2])]
    action, items = recovery_plan(rows, fake_head, merges)
    assert action == "pause"
    assert items == ()


# ---------------------------------------------------------------------------
# Already reverted merge
# ---------------------------------------------------------------------------


def test_already_reverted_merge():
    """Already reverted merge → pause (nothing to revert)."""
    rows, head = _history(["red", "green"])
    sha_red = rows[0][0]
    merges = [_rec(sha_red, item="item-a", reverted=True)]
    action, items = recovery_plan(rows, head, merges)
    assert action == "pause"
    assert items == ()


# ---------------------------------------------------------------------------
# Non-factory commit (not owned by factory set)
# ---------------------------------------------------------------------------


def test_non_factory_commit():
    """A non-factory commit in the red window → pause, no proposed commits.

    The merge records passed have a sha that is NOT in the red window,
    so the red-window shas are absent from the unreverted factory set.
    """
    rows, head = _history(["red", "red", "green"])
    # Pass a merge record whose sha is NOT in the red window.
    # The red-window shas are therefore not in the factory → alert → pause.
    merges = [_rec(_sha(999), item="other-item")]
    action, items = recovery_plan(rows, head, merges)
    assert action == "pause"
    assert items == ()


# ---------------------------------------------------------------------------
# Malformed parent chain raises ValueError
# ---------------------------------------------------------------------------


def test_malformed_parent_chain_raises_value_error():
    """A malformed parent chain (chain break) must raise ValueError."""
    rows = [
        (_sha(3), _sha(1), "red"),  # parent skips _sha(2)
        (_sha(2), _sha(0), "red"),
        (_sha(1), "", "green"),
    ]
    head = rows[0][0]
    merges = [_rec(r[0], item=f"item-{i}") for i, r in enumerate(rows)]
    with pytest.raises(ValueError):
        recovery_plan(rows, head, merges)


# ---------------------------------------------------------------------------
# Inputs remain unchanged
# ---------------------------------------------------------------------------


def test_inputs_unchanged():
    """recovery_plan must not mutate history or merges."""
    rows, head = _history(["red", "red", "green"])
    shas = [r[0] for r in rows]
    original_rows = list(rows)
    original_head = head
    merges = [_rec(s, item=f"item-{i}") for i, s in enumerate(shas)]
    original_merges = list(merges)

    recovery_plan(rows, head, merges)

    assert list(rows) == original_rows
    assert head == original_head
    assert list(merges) == original_merges
