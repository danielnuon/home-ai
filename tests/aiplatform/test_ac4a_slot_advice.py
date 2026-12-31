"""Tests for the agent_slots.recommend pure-computation function.

Validates the recommend function's step advice logic with table-driven tests
covering all reasons, edge cases, and invalid input handling.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

agent_slots = importlib.import_module("agent_slots")
recommend = agent_slots.recommend


# ── helper to build default kwargs ──────────────────────────────────


def _defaults(
    current: int = 4,
    ceiling: int = 8,
    pin: int | None = None,
    ready: int = 10,
    elapsed: int = 1800,
    chat: str = "ok",
    memory: str = "ok",
    verdict: str = "pass",
    locked: bool = False,
) -> dict:
    """Return a valid kwargs dict for recommend.

    Args:
        current: Current agent count (default 4).
        ceiling: Maximum agent count (default 8).
        pin: Pinned count (default None).
        ready: Ready jobs (default 10).
        elapsed: Seconds since last change (default 1800).
        chat: Chat status (default 'ok').
        memory: Memory status (default 'ok').
        verdict: Trial verdict (default 'pass').
        locked: Previous trial failed (default False).

    Returns:
        A dict of keyword arguments suitable for recommend.
    """
    return {
        "current": current,
        "ceiling": ceiling,
        "pin": pin,
        "ready": ready,
        "elapsed": elapsed,
        "chat": chat,
        "memory": memory,
        "verdict": verdict,
        "locked": locked,
    }


# ── rule 1: pin wins over everything ────────────────────────────────


class TestPinWins:
    """A valid pin always wins, regardless of other settings."""

    @pytest.mark.parametrize(
        "memory,chat,verdict,locked",
        [
            ("pressure", "slow", "stream", True),
            ("kill", "slow", "quality", False),
            ("swap", "ok", "hourly", True),
            ("ok", "slow", "speed", False),
        ],
    )
    def test_pin_over_pressure(self, memory, chat, verdict, locked):
        """Pin wins over memory pressure, chat slow, and failed trial."""
        args = _defaults(
            current=4, ceiling=8, pin=2, memory=memory, chat=chat, verdict=verdict, locked=locked
        )
        assert recommend(**args) == (2, "pinned")

    def test_pin_at_1(self):
        """Pin=1 returns (1, 'pinned')."""
        assert recommend(**_defaults(pin=1)) == (1, "pinned")

    def test_pin_at_ceiling(self):
        """Pin at ceiling returns (ceiling, 'pinned')."""
        assert recommend(**_defaults(pin=8, ceiling=8)) == (8, "pinned")


# ── rule 2: memory and chat issues ──────────────────────────────────


class TestMemoryChat:
    """Memory and chat issues step down, memory first."""

    @pytest.mark.parametrize("mem", ["pressure", "kill", "swap"])
    def test_memory_pressure(self, mem):
        """Memory in pressure/kill/swap returns step down with 'memory'."""
        args = _defaults(memory=mem)
        assert recommend(**args) == (3, "memory")

    def test_memory_first_over_chat(self):
        """Memory pressure takes priority over chat slow."""
        args = _defaults(memory="pressure", chat="slow")
        assert recommend(**args) == (3, "memory")

    def test_memory_first_over_verdict(self):
        """Memory pressure takes priority over verdict issues."""
        args = _defaults(memory="pressure", verdict="stream")
        assert recommend(**args) == (3, "memory")

    def test_chat_slow(self):
        """Chat slow returns step down with 'chat'."""
        args = _defaults(chat="slow", memory="ok")
        assert recommend(**args) == (3, "chat")

    def test_memory_at_1(self):
        """Memory pressure at current=1 stays at 1."""
        args = _defaults(current=1, memory="pressure")
        assert recommend(**args) == (1, "memory")


# ── rule 3: verdict issues ──────────────────────────────────────────


class TestVerdictIssues:
    """Verdict issues step down with the verdict name."""

    @pytest.mark.parametrize("verdict", ["stream", "quality", "hourly", "speed"])
    def test_verdict_step_down(self, verdict):
        """Each verdict returns step down with verdict name."""
        args = _defaults(verdict=verdict)
        assert recommend(**args) == (3, verdict)

    def test_verdict_at_1(self):
        """Verdict issues at current=1 stays at 1."""
        args = _defaults(current=1, verdict="stream")
        assert recommend(**args) == (1, "stream")


# ── rule 4: evidence ────────────────────────────────────────────────


class TestEvidence:
    """Non-ok chat, memory, or verdict without a specific verdict reason."""

    def test_chat_not_ok(self):
        """Chat not 'ok' but not 'slow' returns evidence."""
        args = _defaults(chat="unknown")
        assert recommend(**args) == (4, "evidence")

    def test_memory_not_ok(self):
        """Memory not 'ok' but not pressure/kill/swap returns evidence."""
        args = _defaults(memory="degraded")
        assert recommend(**args) == (4, "evidence")

    def test_verdict_not_pass(self):
        """Verdict not 'pass' but not stream/quality/hourly/speed returns evidence."""
        args = _defaults(verdict="unknown")
        assert recommend(**args) == (4, "evidence")

    def test_all_not_ok(self):
        """All three non-ok returns evidence with current."""
        args = _defaults(chat="unknown", memory="degraded", verdict="unknown")
        assert recommend(**args) == (4, "evidence")

    def test_absent_chat(self):
        """Absent chat (empty string) returns evidence."""
        args = _defaults(chat="")
        assert recommend(**args) == (4, "evidence")


# ── rule 5: hold reasons ────────────────────────────────────────────


class TestHoldReasons:
    """Hold current with first applicable hold reason."""

    def test_locked(self):
        """Previous failed trial returns 'locked'."""
        args = _defaults(locked=True)
        assert recommend(**args) == (4, "locked")

    def test_cooldown_1799(self):
        """Elapsed 1799 is within cooldown."""
        args = _defaults(elapsed=1799)
        assert recommend(**args) == (4, "cooldown")

    def test_cooldown_1800(self):
        """Elapsed 1800 is not within cooldown."""
        args = _defaults(elapsed=1800)
        assert recommend(**args) == (5, "trial")

    def test_idle(self):
        """No ready jobs returns 'idle'."""
        args = _defaults(ready=0)
        assert recommend(**args) == (4, "idle")

    def test_ceiling(self):
        """At ceiling returns 'ceiling'."""
        args = _defaults(current=8, ceiling=8)
        assert recommend(**args) == (8, "ceiling")

    def test_locked_over_cooldown(self):
        """Locked takes priority over cooldown."""
        args = _defaults(locked=True, elapsed=1799)
        assert recommend(**args) == (4, "locked")

    def test_cooldown_over_idle(self):
        """Cooldown takes priority over idle."""
        args = _defaults(elapsed=1799, ready=0)
        assert recommend(**args) == (4, "cooldown")

    def test_idle_over_ceiling(self):
        """Idle takes priority over ceiling."""
        args = _defaults(ready=0, current=8, ceiling=8)
        assert recommend(**args) == (8, "idle")


# ── rule 6: trial ───────────────────────────────────────────────────


class TestTrial:
    """All conditions clear → trial with current+1."""

    def test_all_clear(self):
        """All conditions met returns trial."""
        assert recommend(**_defaults()) == (5, "trial")

    def test_current_7_all_clear(self):
        """Current=7 with room returns trial."""
        args = _defaults(current=7, ceiling=8)
        assert recommend(**args) == (8, "trial")

    def test_current_1_all_clear(self):
        """Current=1 with room returns trial."""
        args = _defaults(current=1, ceiling=8)
        assert recommend(**args) == (2, "trial")


# ── boundaries: 1 and 8 ─────────────────────────────────────────────


class TestBoundaries:
    """Edge cases at count boundaries 1 and 8."""

    def test_current_1_no_step_down(self):
        """Current=1 cannot go below 1 on any step-down."""
        assert recommend(**_defaults(current=1, memory="pressure")) == (1, "memory")
        assert recommend(**_defaults(current=1, chat="slow")) == (1, "chat")
        assert recommend(**_defaults(current=1, verdict="stream")) == (1, "stream")

    def test_current_8_ceiling(self):
        """Current=8 at ceiling returns ceiling."""
        assert recommend(**_defaults(current=8, ceiling=8)) == (8, "ceiling")

    def test_current_8_trial_blocked(self):
        """Current=8 cannot trial up."""
        args = _defaults(current=8, ceiling=8)
        assert recommend(**args) == (8, "ceiling")


# ── invalid inputs ──────────────────────────────────────────────────


class TestInvalidInputs:
    """Invalid settings raise ValueError."""

    @pytest.mark.parametrize(
        "current",
        [0, 9, -1, 1.5, "4", None, True],
    )
    def test_bad_current(self, current):
        """Invalid current raises ValueError."""
        with pytest.raises(ValueError):
            recommend(
                current=current,
                ceiling=8,
                pin=None,
                ready=10,
                elapsed=1800,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=False,
            )

    @pytest.mark.parametrize(
        "ceiling",
        [0, 9, 3, -1, 1.5, "8", None, True],
    )
    def test_bad_ceiling(self, ceiling):
        """Invalid ceiling raises ValueError."""
        with pytest.raises(ValueError):
            recommend(
                current=4,
                ceiling=ceiling,
                pin=None,
                ready=10,
                elapsed=1800,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=False,
            )

    @pytest.mark.parametrize(
        "pin",
        [0, 9, -1, 1.5, "2", True, False],
    )
    def test_bad_pin(self, pin):
        """Invalid pin raises ValueError."""
        with pytest.raises(ValueError):
            recommend(
                current=4,
                ceiling=8,
                pin=pin,
                ready=10,
                elapsed=1800,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=False,
            )

    @pytest.mark.parametrize(
        "ready",
        [-1, 1.5, "10", None, True],
    )
    def test_bad_ready(self, ready):
        """Invalid ready raises ValueError."""
        with pytest.raises(ValueError):
            recommend(
                current=4,
                ceiling=8,
                pin=None,
                ready=ready,
                elapsed=1800,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=False,
            )

    @pytest.mark.parametrize(
        "elapsed",
        [-1, 1.5, "1800", None, True],
    )
    def test_bad_elapsed(self, elapsed):
        """Invalid elapsed raises ValueError."""
        with pytest.raises(ValueError):
            recommend(
                current=4,
                ceiling=8,
                pin=None,
                ready=10,
                elapsed=elapsed,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=False,
            )

    @pytest.mark.parametrize(
        "locked",
        [0, 1, "True", None, 1.0],
    )
    def test_bad_locked(self, locked):
        """Invalid locked raises ValueError."""
        with pytest.raises(ValueError):
            recommend(
                current=4,
                ceiling=8,
                pin=None,
                ready=10,
                elapsed=1800,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=locked,
            )

    def test_pin_over_ceiling(self):
        """Pin greater than ceiling raises ValueError."""
        with pytest.raises(ValueError):
            recommend(
                current=4,
                ceiling=8,
                pin=9,
                ready=10,
                elapsed=1800,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=False,
            )

    def test_current_over_ceiling(self):
        """Current greater than ceiling raises ValueError."""
        with pytest.raises(ValueError):
            recommend(
                current=9,
                ceiling=8,
                pin=None,
                ready=10,
                elapsed=1800,
                chat="ok",
                memory="ok",
                verdict="pass",
                locked=False,
            )


# ── no skipped steps ────────────────────────────────────────────────


class TestNoSkippedSteps:
    """Steps are never skipped; always change by at most 1."""

    @pytest.mark.parametrize(
        "args",
        [
            _defaults(pin=3),
            _defaults(memory="pressure"),
            _defaults(chat="slow"),
            _defaults(verdict="stream"),
            _defaults(verdict="quality"),
            _defaults(verdict="hourly"),
            _defaults(verdict="speed"),
            _defaults(chat="bad"),
            _defaults(memory="degraded"),
            _defaults(locked=True),
            _defaults(elapsed=1799),
            _defaults(ready=0),
            _defaults(current=8, ceiling=8),
        ],
    )
    def test_no_skipped_steps(self, args):
        """No reason skips more than 1 step."""
        new_count, _ = recommend(**args)
        assert abs(new_count - args["current"]) <= 1
