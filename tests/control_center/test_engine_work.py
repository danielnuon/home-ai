"""Tests for work.overview (spec 15.8.9, Phase 9 slice 6)."""

from datetime import UTC, datetime, timedelta
from typing import Any

from hypothesis import given
from hypothesis import strategies as st

from aiplatform.pipeline_engine.endpoints import STATE_ORDER
from control_center.backends.engine.chat import thread_contract
from control_center.backends.engine.work import overview

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def view(
    tid: str,
    state: str,
    *,
    last: datetime = NOW,
    resolved: datetime | None = None,
    archived: datetime | None = None,
) -> dict[str, Any]:
    """Build a thread view dict for testing."""
    return {
        "id": tid,
        "title": f"Thread {tid}",
        "lead": "atlas",
        "kind": "conversation",
        "state": state,
        "data_class": "internal",
        "temporary": False,
        "learn": True,
        "parent_thread": None,
        "created": "2026-12-01T09:00:00+00:00",
        "last_activity": last.isoformat(),
        "outcome": "done" if resolved else None,
        "resolved_at": resolved.isoformat() if resolved else None,
        "archived_at": archived.isoformat() if archived else None,
        "blocked_code": None,
        "waiting_on": None,
        "sessions": [],
    }


def ids(threads) -> list[str]:
    """Return thread ids from a list of Thread objects."""
    return [t.id for t in threads]


def test_empty_input():
    """Test 1: empty input gives three empty lists."""
    result = overview([], NOW)
    assert result.open == []
    assert result.recently_resolved == []
    assert result.archived == []


def test_open_state_order():
    """Test 2: open order follows STATE_ORDER.

    Input: a=idle, b=blocked, c=working, d=needs_owner,
    e=waiting, f=paused, g=review_ready.
    Expected: ["b", "d", "f", "c", "g", "e", "a"].
    """
    views = [
        view("a", "idle"),
        view("b", "blocked"),
        view("c", "working"),
        view("d", "needs_owner"),
        view("e", "waiting"),
        view("f", "paused"),
        view("g", "review_ready"),
    ]
    result = overview(views, NOW)
    assert ids(result.open) == ["b", "d", "f", "c", "g", "e", "a"]


def test_open_newest_first():
    """Test 3: two working views, newest first."""
    x = view("x", "working", last=NOW - timedelta(hours=2))
    y = view("y", "working", last=NOW)
    result = overview([x, y], NOW)
    assert ids(result.open) == ["y", "x"]


def test_resolved_boundaries():
    """Test 4: resolved view timing boundaries.

    1 day ago -> recently_resolved, 7 days exactly -> archived,
    6 days 23 hours -> recently_resolved.
    """
    r1 = view("r1", "resolved", resolved=NOW - timedelta(days=1))
    r7 = view("r7", "resolved", resolved=NOW - timedelta(days=7))
    r6_23 = view("r6_23", "resolved", resolved=NOW - timedelta(days=6, hours=23))

    result = overview([r1, r7, r6_23], NOW)
    assert ids(result.recently_resolved) == ["r1", "r6_23"]
    assert ids(result.archived) == ["r7"]


def test_resolved_with_archived_at():
    """Test 5: resolved view with archived_at set goes to archived."""
    r = view("r", "resolved", resolved=NOW - timedelta(hours=1), archived=NOW - timedelta(hours=1))
    result = overview([r], NOW)
    assert ids(result.archived) == ["r"]
    assert ids(result.recently_resolved) == []


def test_archived_state():
    """Test 6: archived state view.

    State becomes 'resolved' in the Thread, input dict unchanged.
    """
    a = view("a", "archived", resolved=NOW - timedelta(days=1))
    result = overview([a], NOW)
    assert len(result.archived) == 1
    assert result.archived[0].state == "resolved"
    assert a["state"] == "archived"


def test_newest_first_in_lists():
    """Test 7: recently_resolved and archived newest first."""
    r1 = view("r1", "resolved", resolved=NOW - timedelta(days=1))
    r2 = view("r2", "resolved", resolved=NOW - timedelta(days=2))
    a1 = view("a1", "resolved", resolved=NOW - timedelta(days=8))
    a2 = view("a2", "resolved", resolved=NOW - timedelta(days=10))

    result = overview([r1, r2, a1, a2], NOW)
    assert ids(result.recently_resolved) == ["r1", "r2"]
    assert ids(result.archived) == ["a1", "a2"]


def test_unknown_state_skipped():
    """Test 8: unknown state skipped, other views still returned."""
    h = view("h", "hibernating")
    a = view("a", "idle")
    result = overview([h, a], NOW)
    assert ids(result.open) == ["a"]
    assert ids(result.recently_resolved) == []
    assert ids(result.archived) == []


def test_thread_contract_match():
    """Test 9: Thread objects match thread_contract output."""
    v = view("n", "needs_owner")
    result = overview([v], NOW)
    assert len(result.open) == 1
    assert result.open[0] == thread_contract(v)


def test_different_offsets():
    """Test 10: times with different offsets compare as instants.

    05:00:00-08:00 = 13:00 UTC, listed before 12:30:00+00:00.
    """
    v1 = view("v1", "working", last=NOW)
    v1["last_activity"] = "2026-12-10T05:00:00-08:00"
    v2 = view("v2", "working", last=NOW)
    v2["last_activity"] = "2026-12-10T12:30:00+00:00"
    result = overview([v1, v2], NOW)
    assert ids(result.open) == ["v1", "v2"]


state_strategy = st.sampled_from([*list(STATE_ORDER), "archived"])


@given(
    st.lists(
        st.tuples(state_strategy, st.integers(0, 30)),
        min_size=0,
        max_size=12,
    )
)
def test_hypothesis_partition(states_days):
    """Hypothesis: every input id appears in exactly one list."""
    views = []
    for i, (state, days_ago) in enumerate(states_days):
        if state in {"resolved", "archived"}:
            v = view(f"t{i}", state, resolved=NOW - timedelta(days=days_ago))
        else:
            v = view(f"t{i}", state, last=NOW - timedelta(days=days_ago))
        views.append(v)

    result = overview(views, NOW)

    all_ids = set(f"t{i}" for i in range(len(states_days)))
    found_ids = (
        set(ids(result.open)) | set(ids(result.recently_resolved)) | set(ids(result.archived))
    )
    assert found_ids == all_ids

    for t in result.open:
        assert t.state != "resolved"
