"""Tests for main_watch.response — offline CI-window + factory ownership decisions.

Uses one-shot histories with a known green, two factory reds, a red owned by another
source, red plus pending, missing green, green head, stale snapshot and an invalid
chain.  Asserts exact actions, order and no mutation.
"""

import importlib
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
main_watch = importlib.import_module("main_watch")


# Helper: build a chain of commits (newest first).
# Each entry is (sha, parent_sha, state).  Parent of the last entry is "".
def _chain(states: list[str]) -> list[tuple[str, str, str]]:
    """Build a chain of *states* newest first, with sequential sha suffixes."""
    rows: list[tuple[str, str, str]] = []
    for i, state in enumerate(states):
        sha = f"00000000000000000000000000000000000000{i + 1:02d}"
        if i == len(states) - 1:
            parent = ""
        else:
            parent = f"00000000000000000000000000000000000000{i + 2:02d}"
        rows.append((sha, parent, state))
    return rows


def _factory(*shas: str) -> set[str]:
    """Return a factory set containing the given shas."""
    return set(shas)


# C1: Empty history → pause
def test_empty_history() -> None:
    """Empty history yields pause with no shas."""
    history: list[tuple[str, str, str]] = []
    head = "0000000000000000000000000000000000000000"
    factory: set[str] = set()
    action, shas = main_watch.response(history, head, factory)
    assert action == "pause"
    assert shas == ()


# C2: One-shot history with a known green (head is green) → healthy
def test_green_head() -> None:
    """Green head returns healthy with no shas."""
    history = _chain(["green"])
    head = history[0][0]
    factory: set[str] = set()
    action, shas = main_watch.response(history, head, factory)
    assert action == "healthy"
    assert shas == ()


# C3: Two factory reds → propose with newest-first shas
def test_two_factory_reds() -> None:
    """Two red commits owned by factory returns propose with newest-first shas."""
    history = _chain(["red", "red", "green"])
    head = history[0][0]
    factory = _factory(history[0][0], history[1][0])
    action, shas = main_watch.response(history, head, factory)
    assert action == "propose"
    # oldest first from since_last_green, then newest-first from revert_plan
    assert shas == (history[0][0], history[1][0])


# C4: A red owned by another source → pause (alert)
def test_red_owned_by_another_source() -> None:
    """Red not in factory returns pause with alert."""
    history = _chain(["red", "green"])
    head = history[0][0]
    factory: set[str] = set()  # empty factory
    action, shas = main_watch.response(history, head, factory)
    assert action == "pause"
    assert shas == ()


# C5: Red plus pending → pause (no reliable window)
def test_red_plus_pending() -> None:
    """Pending in the window breaks the window → pause."""
    history = _chain(["red", "pending", "green"])
    head = history[0][0]
    factory: set[str] = set()
    action, shas = main_watch.response(history, head, factory)
    assert action == "pause"
    assert shas == ()


# C6: Missing green → pause (no reliable window)
def test_missing_green() -> None:
    """No green commit in history → pause."""
    history = _chain(["red", "red"])
    head = history[0][0]
    factory: set[str] = set()
    action, shas = main_watch.response(history, head, factory)
    assert action == "pause"
    assert shas == ()


# C7: Stale snapshot (head mismatch) → pause
def test_stale_snapshot() -> None:
    """Head does not match history[0] → pause."""
    history = _chain(["red", "green"])
    stale_head = "0000000000000000000000000000000000000099"
    factory: set[str] = set()
    action, shas = main_watch.response(history, stale_head, factory)
    assert action == "pause"
    assert shas == ()


# C8: Invalid chain → propagates ValueError
def test_invalid_chain() -> None:
    """Bad chain raises ValueError."""
    history: list[tuple[str, str, str]] = [
        ("0000000000000000000000000000000000000001", "", "red"),
        (
            "0000000000000000000000000000000000000002",
            "0000000000000000000000000000000000000001",
            "green",
        ),
    ]
    head = history[0][0]
    factory: set[str] = set()
    with pytest.raises(ValueError):
        main_watch.response(history, head, factory)


# C9: No mutation of history or factory
def test_no_mutation() -> None:
    """Response must not mutate history or factory."""
    history = _chain(["red", "red", "green"])
    head = history[0][0]
    factory = _factory(history[0][0], history[1][0])
    history_copy = list(history)
    factory_copy = set(factory)
    main_watch.response(history, head, factory)
    assert history == history_copy
    assert factory == factory_copy


# C10: Single red owned by factory → propose
def test_single_factory_red() -> None:
    """Single red commit owned by factory returns propose."""
    history = _chain(["red", "green"])
    head = history[0][0]
    factory = _factory(history[0][0])
    action, shas = main_watch.response(history, head, factory)
    assert action == "propose"
    assert shas == (history[0][0],)


# C11: Mixed factory and non-factory reds → pause (alert)
def test_mixed_factory_reds() -> None:
    """Mixed ownership returns pause with alert."""
    history = _chain(["red", "red", "green"])
    head = history[0][0]
    # Only one of the two reds is in factory
    factory = _factory(history[1][0])
    action, shas = main_watch.response(history, head, factory)
    assert action == "pause"
    assert shas == ()
