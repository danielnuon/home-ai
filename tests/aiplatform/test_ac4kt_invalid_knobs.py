"""Tests for agent_slots.recommend invalid input validation.

Exercises recommend with invalid keyword arguments, requiring ValueError that
names exactly the invalid field at the start of the message.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
import importlib

agent_slots = importlib.import_module("agent_slots")
recommend = agent_slots.recommend


# ── helper: build a valid kwargs dict ───────────────────────────────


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


# ── current: out of range ──────────────────────────────────────────


class TestCurrentOutOfRange:
    """current must be between 1 and 8."""

    def test_current_zero(self):
        """current=0 raises ValueError naming current."""
        with pytest.raises(ValueError, match=r"^current must be between 1 and 8"):
            recommend(**_defaults(current=0))

    def test_current_nine(self):
        """current=9 raises ValueError naming current."""
        with pytest.raises(ValueError, match=r"^current must be between 1 and 8"):
            recommend(**_defaults(current=9))


# ── ceiling: out of range ──────────────────────────────────────────


class TestCeilingOutOfRange:
    """ceiling must be between current and 8."""

    def test_ceiling_zero(self):
        """ceiling=0 raises ValueError naming ceiling."""
        with pytest.raises(ValueError, match=r"^ceiling must be between current and 8"):
            recommend(**_defaults(ceiling=0))

    def test_ceiling_nine(self):
        """ceiling=9 raises ValueError naming ceiling."""
        with pytest.raises(ValueError, match=r"^ceiling must be between current and 8"):
            recommend(**_defaults(ceiling=9))


# ── pin: out of range ──────────────────────────────────────────────


class TestPinOutOfRange:
    """pin must be between 1 and ceiling."""

    def test_pin_over_ceiling(self):
        """pin > ceiling raises ValueError naming pin."""
        with pytest.raises(ValueError, match=r"^pin must be between 1 and ceiling"):
            recommend(**_defaults(pin=9))

    def test_pin_zero(self):
        """pin=0 raises ValueError naming pin."""
        with pytest.raises(ValueError, match=r"^pin must be between 1 and ceiling"):
            recommend(**_defaults(pin=0))


# ── ready / elapsed: negative ──────────────────────────────────────


class TestNegativeReadyElapsed:
    """ready and elapsed must be non-negative."""

    def test_negative_ready(self):
        """ready=-1 raises ValueError naming ready."""
        with pytest.raises(ValueError, match=r"^ready must be non-negative"):
            recommend(**_defaults(ready=-1))

    def test_negative_elapsed(self):
        """elapsed=-1 raises ValueError naming elapsed."""
        with pytest.raises(ValueError, match=r"^elapsed must be non-negative"):
            recommend(**_defaults(elapsed=-1))


# ── wrong type for number fields ───────────────────────────────────


class TestWrongTypeIntFields:
    """Each number field must be a plain int, not bool/float/string."""

    @pytest.mark.parametrize("field", ["current", "ceiling", "pin", "ready", "elapsed"])
    def test_float_value(self, field: str):
        """float value for {field} raises ValueError naming {field}."""
        with pytest.raises(ValueError, match=rf"^{field} must be a plain int"):
            kwargs = _defaults(**{field: 1.5})
            recommend(**kwargs)

    @pytest.mark.parametrize("field", ["current", "ceiling", "pin", "ready", "elapsed"])
    def test_string_value(self, field: str):
        """string value for {field} raises ValueError naming {field}."""
        with pytest.raises(ValueError, match=rf"^{field} must be a plain int"):
            kwargs = _defaults(**{field: "4"})
            recommend(**kwargs)

    @pytest.mark.parametrize("field", ["current", "ceiling", "pin", "ready", "elapsed"])
    def test_bool_value(self, field: str):
        """bool value for {field} raises ValueError naming {field}."""
        with pytest.raises(ValueError, match=rf"^{field} must be a plain int"):
            kwargs = _defaults(**{field: True})
            recommend(**kwargs)


# ── locked: wrong type ─────────────────────────────────────────────


class TestLockedWrongType:
    """locked must be a bool."""

    def test_locked_int(self):
        """locked=1 raises ValueError naming locked."""
        with pytest.raises(ValueError, match=r"^locked must be a bool"):
            recommend(**_defaults(locked=1))

    def test_locked_none(self):
        """locked=None raises ValueError naming locked."""
        with pytest.raises(ValueError, match=r"^locked must be a bool"):
            recommend(**_defaults(locked=None))

    def test_locked_string(self):
        """locked='false' raises ValueError naming locked."""
        with pytest.raises(ValueError, match=r"^locked must be a bool"):
            recommend(**_defaults(locked="false"))

    def test_locked_float(self):
        """locked=0.0 raises ValueError naming locked."""
        with pytest.raises(ValueError, match=r"^locked must be a bool"):
            recommend(**_defaults(locked=0.0))


# ── valid control cases ────────────────────────────────────────────


class TestValidControls:
    """Valid inputs should succeed without raising."""

    def test_valid_8_8(self):
        """current=8, ceiling=8 is valid."""
        result = recommend(**_defaults(current=8, ceiling=8))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_ready_zero(self):
        """ready=0 is valid."""
        result = recommend(**_defaults(ready=0))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_elapsed_zero(self):
        """elapsed=0 is valid."""
        result = recommend(**_defaults(elapsed=0))
        assert isinstance(result, tuple)
        assert len(result) == 2


# ── int subtype at supported limit ─────────────────────────────────


class TestIntSubtypeLimit:
    """Test int subtype at the documented supported limit values."""

    def test_int_subclass_current_limit_low(self):
        """int subclass at current=1 is valid."""

        class MyInt(int):
            pass

        result = recommend(**_defaults(current=MyInt(1)))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_int_subclass_current_limit_high(self):
        """int subclass at current=8 is valid."""

        class MyInt(int):
            pass

        result = recommend(**_defaults(current=MyInt(8)))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_int_subclass_ceiling_limit_low(self):
        """int subclass at ceiling=4 is valid (matches current)."""

        class MyInt(int):
            pass

        result = recommend(**_defaults(current=4, ceiling=MyInt(4)))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_int_subclass_ceiling_limit_high(self):
        """int subclass at ceiling=8 is valid."""

        class MyInt(int):
            pass

        result = recommend(**_defaults(ceiling=MyInt(8)))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_int_subclass_pin_limit(self):
        """int subclass at pin=4 is valid."""

        class MyInt(int):
            pass

        result = recommend(**_defaults(pin=MyInt(4)))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_int_subclass_ready_limit(self):
        """int subclass at ready=10 is valid."""

        class MyInt(int):
            pass

        result = recommend(**_defaults(ready=MyInt(10)))
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_int_subclass_elapsed_limit(self):
        """int subclass at elapsed=1800 is valid."""

        class MyInt(int):
            pass

        result = recommend(**_defaults(elapsed=MyInt(1800)))
        assert isinstance(result, tuple)
        assert len(result) == 2
