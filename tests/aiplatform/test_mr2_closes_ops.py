"""The finance.closes and finance.close operations (mr2)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate.server import GateServer
from aiplatform.operations import finance_closes, finance_ops
from aiplatform.operations.service import VIEW_GRANT, OpsService
from control_center.backends.errors import ConflictError, StepUpRequiredError
from control_center.backends.ops import client as ops_client
from tests.aiplatform.gate_fixtures import World, build_world

PURPOSE = "restricted_view:finance"
ON = {"stepup.restricted_views": "on"}
OFF = {"stepup.restricted_views": "off"}


# The gate's redeem_view_proof op ----------------------------------------------------------------


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A gate with the Owner's passkey enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    yield world


def _as(world: World, account: str) -> Any:
    server = GateServer(world.gate, lambda _uid: account)
    return lambda op, **fields: server.handle(0, {"op": op, **fields})


def test_only_root_redeems_a_view_proof(world: World) -> None:
    """Brain and the agents can't spend a view proof themselves; root can, once."""
    proof = world.proof()
    for account in ("aiportal", "aitools"):
        answer = _as(world, account)("redeem_view_proof", purpose=PURPOSE, proof=proof)
        assert answer == {"ok": False, "error": "denied"}
    root = _as(world, "root")
    assert root("redeem_view_proof", purpose=PURPOSE, proof=proof) == {"ok": True, "result": None}
    assert any(PURPOSE in str(event) for event in world.audit.events)
    again = root("redeem_view_proof", purpose=PURPOSE, proof=proof)
    assert again["ok"] is False and again["error"] == "step_up_required"


def test_root_needs_a_real_passkey_proof(world: World) -> None:
    """Root's desk channel never stands in for the passkey: no or a made-up proof is refused."""
    root = _as(world, "root")
    for proof in ("", "made-up"):
        answer = root("redeem_view_proof", purpose=PURPOSE, proof=proof)
        assert answer["ok"] is False and answer["error"] == "step_up_required"
    assert root("redeem_view_proof", purpose=PURPOSE)["error"] == "bad_request"


def test_only_known_views_take_a_proof(world: World) -> None:
    """A proof can't be spent under another purpose, and stays good for the right one."""
    proof = world.proof()
    root = _as(world, "root")
    for purpose in ("restricted_view:tax", "approve", ""):
        assert root("redeem_view_proof", purpose=purpose, proof=proof)["error"] == "bad_request"
    assert root("redeem_view_proof", purpose=PURPOSE, proof=proof)["ok"]


# The daemon's view grant ------------------------------------------------------------------------


class Clock:
    """A clock the test moves."""

    def __init__(self) -> None:
        """Start at noon UTC on 2026-12-17."""
        self.now = datetime(2026, 12, 17, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        """The current test time."""
        return self.now


@pytest.fixture
def daemon(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """An OpsService whose finance.closes/read_close reads report stepped_up."""
    state: dict[str, Any] = {"settings": dict(ON), "kill": False, "good": set(), "spent": []}

    def list_closes(
        *args: Any,
        stepped_up: bool = False,
        **_kw: Any,
    ) -> dict[str, Any]:
        if finance_ops.needs_step_up(args[-1]) and not stepped_up:
            raise finance_ops.FinanceStepUpError("Confirm with your passkey to open Finance.")
        return {"months": ["2026-01", "2026-02"], "stepped_up": stepped_up}

    def read_close(
        *args: Any,
        stepped_up: bool = False,
        **_kw: Any,
    ) -> dict[str, Any]:
        # args: principal, month, settings; stepped_up is keyword-only
        if finance_ops.needs_step_up(args[2]) and not stepped_up:
            raise finance_ops.FinanceStepUpError("Confirm with your passkey to open Finance.")
        month = args[1]
        if month == "2026-01":
            return {"text": "close text", "stepped_up": stepped_up}
        return {"text": None, "stepped_up": stepped_up}

    monkeypatch.setattr(finance_closes, "list_closes", list_closes)
    monkeypatch.setattr(finance_closes, "read_close", read_close)

    def gate(op: str) -> Any:
        return state["settings"] if op == "settings" else {"all": state["kill"]}

    def redeem(proof: str) -> bool:
        state["spent"].append(proof)
        if proof in state["good"]:
            state["good"].discard(proof)
            return True
        return False

    clock = Clock()
    service = OpsService(
        scheduler=None,  # type: ignore[arg-type]  # finance reads never touch it
        rules=[],
        watchdog_status=tmp_path / "w.json",
        backup_status=tmp_path / "b.json",
        callers=frozenset({1}),
        gate=gate,
        clock=clock,
        redeem_view_proof=redeem,
        restricted_path=tmp_path / "r.db",
    )

    def ask(op: str = "finance.closes", **fields: Any) -> dict[str, Any]:
        return service.handle(1, {"op": op, "principal": "owner", **fields})

    return ask, state, clock


def test_no_proof_asks_for_the_passkey(daemon: Any) -> None:
    """Without a grant or proof the daemon answers step_up_required, and spends nothing."""
    ask, state, _clock = daemon
    answer = ask()
    assert answer == {
        "ok": False,
        "error": "step_up_required",
        "message": "Confirm with your passkey to open Finance.",
    }
    assert ask("finance.close", month="2026-01")["error"] == "step_up_required"
    assert state["spent"] == []


def test_a_good_proof_opens_closes_for_five_minutes(daemon: Any) -> None:
    """One proof opens finance.closes and finance.close until the grant ends."""
    ask, state, clock = daemon
    state["good"].add("p1")
    assert ask(proof="p1")["result"]["stepped_up"] is True
    clock.now += VIEW_GRANT - timedelta(seconds=1)
    assert ask("finance.close", month="2026-01")["result"]["stepped_up"] is True
    assert ask(proof="p1")["ok"]  # still in the grant: the proof is not spent again
    assert state["spent"] == ["p1"]
    clock.now += timedelta(seconds=1)
    assert ask()["error"] == "step_up_required"
    assert ask("finance.close", month="2026-01")["error"] == "step_up_required"


def test_a_bad_proof_opens_nothing(daemon: Any) -> None:
    """A refused proof leaves Finance locked."""
    ask, state, _clock = daemon
    for proof in ("nope", "", 7, None):
        assert ask(proof=proof)["error"] == "step_up_required"
    assert state["spent"] == ["nope"]
    assert ask()["error"] == "step_up_required"


def test_the_kill_switch_ends_the_grant(daemon: Any) -> None:
    """Pulling the kill switch ends a live grant; it doesn't come back when it is released."""
    ask, state, _clock = daemon
    state["good"].add("p1")
    assert ask(proof="p1")["ok"]
    state["kill"] = True
    assert ask()["error"] == "step_up_required"
    state["kill"] = False
    assert ask()["error"] == "step_up_required"


def test_with_the_setting_off_no_proof_is_spent(daemon: Any) -> None:
    """``off`` reads without a step-up and never spends a proof Brain forwards."""
    ask, state, _clock = daemon
    state["settings"] = dict(OFF)
    state["good"].add("p1")
    assert ask(proof="p1")["result"]["stepped_up"] is False
    assert state["spent"] == []


def test_a_grant_ends_on_time_across_setting_changes(daemon: Any) -> None:
    """A grant from before the setting went off and on again still ends on time."""
    ask, state, clock = daemon
    state["good"].add("p1")
    assert ask(proof="p1")["ok"]
    state["settings"] = dict(OFF)
    assert ask()["ok"]
    state["settings"] = dict(ON)
    clock.now += VIEW_GRANT
    assert ask()["error"] == "step_up_required"


def test_finance_close_gives_text_and_none(daemon: Any) -> None:
    """finance.close returns the filed text for a valid month, None for another."""
    ask, state, _clock = daemon
    state["good"].add("p1")
    result = ask("finance.close", month="2026-01", proof="p1")
    assert result["result"]["text"] == "close text"
    result = ask("finance.close", month="2027-01", proof="p1")
    assert result["result"]["text"] is None


def test_non_root_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A caller that isn't Brain or root is refused."""
    state: dict[str, Any] = {"settings": dict(ON), "kill": False, "good": set(), "spent": []}

    def list_closes(*args: Any, **_kw: Any) -> dict[str, Any]:
        return {"months": [], "stepped_up": False}

    def read_close(*args: Any, **_kw: Any) -> dict[str, Any]:
        return {"text": "close text", "stepped_up": False}

    monkeypatch.setattr(finance_closes, "list_closes", list_closes)
    monkeypatch.setattr(finance_closes, "read_close", read_close)

    def gate(op: str) -> Any:
        return state["settings"] if op == "settings" else {"all": state["kill"]}

    def redeem(proof: str) -> bool:
        state["spent"].append(proof)
        if proof in state["good"]:
            state["good"].discard(proof)
            return True
        return False

    clock = Clock()
    service = OpsService(
        scheduler=None,  # type: ignore[arg-type]
        rules=[],
        watchdog_status=tmp_path / "w.json",
        backup_status=tmp_path / "b.json",
        callers=frozenset({1}),
        gate=gate,
        clock=clock,
        redeem_view_proof=redeem,
        restricted_path=tmp_path / "r.db",
    )
    answer = service.handle(99, {"op": "finance.closes", "principal": "owner", "proof": "p1"})
    assert answer == {"ok": False, "error": "refused"}
    answer = service.handle(99, {"op": "finance.close", "principal": "owner", "month": "2026-01"})
    assert answer == {"ok": False, "error": "refused"}


# Brain's side -----------------------------------------------------------------------------------


def test_brain_maps_the_daemons_answer(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """step_up_required becomes StepUpRequiredError (403); other refusals stay conflicts."""
    answers = iter(
        [
            {"ok": False, "error": "step_up_required", "message": "Confirm with your passkey."},
            {"ok": False, "error": "conflict", "message": "Unknown principal."},
        ]
    )
    monkeypatch.setattr(ops_client, "call", lambda *_a, **_k: next(answers))
    client = ops_client.OpsClient(tmp_path / "ops.sock")
    with pytest.raises(StepUpRequiredError, match="passkey"):
        client.call("finance.closes", principal="owner", proof=None)
    with pytest.raises(ConflictError, match="Unknown principal") as refused:
        client.call("finance.closes", principal="owner", proof=None)
    assert not isinstance(refused.value, StepUpRequiredError)
