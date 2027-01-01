"""Tests for derive_state."""

from aiplatform.pipeline_engine.store import derive_state


def test_no_sessions_gives_idle():
    """No sessions give idle."""
    assert derive_state({"resolved_at": None}, []) == "idle"


def test_ended_session_gives_idle():
    """One session with state ended gives idle."""
    thread = {"resolved_at": None}
    sessions = [{"state": "ended", "waiting_on": None}]
    assert derive_state(thread, sessions) == "idle"


def test_resolved_thread_with_blocked_session_gives_resolved():
    """A thread with resolved_at set and a blocked session gives resolved."""
    thread = {"resolved_at": "2024-01-01T00:00:00"}
    sessions = [{"state": "blocked", "waiting_on": None}]
    assert derive_state(thread, sessions) == "resolved"


def test_blocked_session_with_waiting_owner_session_gives_blocked():
    """A blocked session beside one that waits for the owner gives blocked."""
    thread = {"resolved_at": None}
    sessions = [
        {"state": "blocked", "waiting_on": None},
        {"state": "waiting", "waiting_on": "owner"},
    ]
    assert derive_state(thread, sessions) == "blocked"


def test_waiting_owner_session_with_running_session_gives_needs_owner():
    """A session that waits for the owner beside a running one gives needs_owner."""
    thread = {"resolved_at": None}
    sessions = [
        {"state": "waiting", "waiting_on": "owner"},
        {"state": "running", "waiting_on": None},
    ]
    assert derive_state(thread, sessions) == "needs_owner"


def test_paused_with_ended_gives_paused():
    """Paused with ended gives paused."""
    thread = {"resolved_at": None}
    sessions = [{"state": "paused", "waiting_on": None}, {"state": "ended", "waiting_on": None}]
    assert derive_state(thread, sessions) == "paused"


def test_paused_with_queued_gives_working():
    """Paused with queued gives working."""
    thread = {"resolved_at": None}
    sessions = [{"state": "paused", "waiting_on": None}, {"state": "queued", "waiting_on": None}]
    assert derive_state(thread, sessions) == "working"


def test_waiting_on_tool_gives_waiting():
    """A session that waits on tool gives waiting."""
    thread = {"resolved_at": None}
    sessions = [{"state": "waiting", "waiting_on": "tool"}]
    assert derive_state(thread, sessions) == "waiting"
