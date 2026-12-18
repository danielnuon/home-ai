"""VaultService.stepped_up: the in-memory restricted view grant after a passkey proof."""

from pathlib import Path

from aiplatform.aivault.service import VIEW_GRANT_S, VaultService


class Gate:
    """A stand-in gate: records proofs, answers with ``answer`` or raises ``error``."""

    def __init__(self, answer: bool = True, error: Exception | None = None) -> None:
        """Answer ``answer``, or raise ``error`` when it is set."""
        self.answer = answer
        self.error = error
        self.seen: list[str] = []
        self.killed = False

    def redeem(self, proof: str) -> bool:
        """Record ``proof`` and answer."""
        self.seen.append(proof)
        if self.error is not None:
            raise self.error
        return self.answer


def _service(tmp_path: Path, gate: Gate | None, now: list[float]) -> VaultService:
    return VaultService(
        tmp_path,
        1,
        2,
        redeem_view_proof=gate.redeem if gate else None,
        killed=lambda: bool(gate and gate.killed),
        clock=lambda: now[0],
    )


def test_no_or_bad_proof_never_reaches_the_gate(tmp_path: Path) -> None:
    """None, empty and non-string proofs are refused without calling the gate."""
    gate = Gate()
    service = _service(tmp_path, gate, [100.0])
    assert [service.stepped_up(p) for p in (None, "", 123, b"x")] == [False] * 4
    assert gate.seen == []


def test_good_proof_opens_a_grant_spent_once(tmp_path: Path) -> None:
    """A good proof is spent once; later reads ride the grant until it ends."""
    gate, now = Gate(), [100.0]
    service = _service(tmp_path, gate, now)
    assert service.stepped_up("p1") is True
    now[0] = 100.0 + VIEW_GRANT_S - 0.001
    assert service.stepped_up(None) is True
    assert service.stepped_up("p2") is True
    assert gate.seen == ["p1"]
    now[0] = 100.0 + VIEW_GRANT_S
    assert service.stepped_up(None) is False


def test_refused_or_failing_gate_gives_no_grant(tmp_path: Path) -> None:
    """A refused proof, or a gate that raises, is a refusal and opens nothing."""
    for gate in (Gate(answer=False), Gate(error=RuntimeError("down"))):
        service = _service(tmp_path, gate, [100.0])
        assert service.stepped_up("p") is False
        assert service.stepped_up(None) is False


def test_kill_switch_ends_the_grant_for_good(tmp_path: Path) -> None:
    """The kill switch refuses even a live grant and clears it."""
    gate, now = Gate(), [100.0]
    service = _service(tmp_path, gate, now)
    assert service.stepped_up("p") is True
    gate.killed = True
    assert service.stepped_up("p2") is False
    gate.killed = False
    assert service.stepped_up(None) is False
    assert gate.seen == ["p"]


def test_no_gate_means_no_grant(tmp_path: Path) -> None:
    """Without a redeemer (tests, no gate) no proof is ever good."""
    assert _service(tmp_path, None, [100.0]).stepped_up("p") is False
