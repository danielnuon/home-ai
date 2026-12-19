"""Tests for the gate wiring in aivault's __main__ module."""

from typing import Any

from aiplatform.aivault.__main__ import gate_killed, gate_redeemer
from aiplatform.approval_gate.client import GateRefusedError


class FakeGate:
    """A fake gate that records calls and returns or raises what each test sets."""

    def __init__(self) -> None:
        """Initialize the fake gate with empty call history."""
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._return: Any = None
        self._raise: Exception | None = None

    def call(self, op: str, **fields: Any) -> Any:  # type: ignore[arg-type]
        """Record the call and return or raise the configured response."""
        self.calls.append((op, fields))
        if self._raise is not None:
            raise self._raise
        return self._return


def test_redeemer_sends_redeem_view_proof_with_purpose_and_proof() -> None:
    """The redeemer sends redeem_view_proof with purpose and the proof; True."""
    gate = FakeGate()
    gate._return = None
    redeem = gate_redeemer(gate)
    result = redeem("my-proof")
    assert result is True
    assert gate.calls == [
        ("redeem_view_proof", {"purpose": "restricted_view:vault", "proof": "my-proof"})
    ]


def test_redeemer_gate_refused_returns_false() -> None:
    """GateRefusedError -> False."""
    gate = FakeGate()
    gate._raise = GateRefusedError("step_up_required", "x")
    redeem = gate_redeemer(gate)
    result = redeem("my-proof")
    assert result is False


def test_redeemer_oserror_returns_false() -> None:
    """OSError -> False."""
    gate = FakeGate()
    gate._raise = OSError("connection refused")
    redeem = gate_redeemer(gate)
    result = redeem("my-proof")
    assert result is False


def test_killed_true_for_all_true() -> None:
    """killed() is True for {"all": True}."""
    gate = FakeGate()
    gate._return = {"all": True}
    killed = gate_killed(gate)
    assert killed() is True


def test_killed_false_for_all_false() -> None:
    """killed() is False for {"all": False}."""
    gate = FakeGate()
    gate._return = {"all": False}
    killed = gate_killed(gate)
    assert killed() is False


def test_killed_false_for_empty_dict() -> None:
    """killed() is False for {}."""
    gate = FakeGate()
    gate._return = {}
    killed = gate_killed(gate)
    assert killed() is False


def test_killed_true_on_gate_refused_error() -> None:
    """killed() is True when the gate raises GateRefusedError."""
    gate = FakeGate()
    gate._raise = GateRefusedError("denied", "no")
    killed = gate_killed(gate)
    assert killed() is True


def test_killed_true_on_oserror() -> None:
    """killed() is True when the gate raises OSError."""
    gate = FakeGate()
    gate._raise = OSError("connection refused")
    killed = gate_killed(gate)
    assert killed() is True


def test_garbled_gate_answer_fails_closed() -> None:
    """A ValueError (garbled reply) is a refused proof and a pulled kill switch."""
    gate = FakeGate()
    gate._raise = ValueError("not json")
    assert gate_redeemer(gate)("p") is False  # type: ignore[arg-type]
    assert gate_killed(gate)() is True  # type: ignore[arg-type]
