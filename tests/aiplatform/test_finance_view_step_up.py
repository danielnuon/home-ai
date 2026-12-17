"""The Finance page step-up (decision 252): gate op, daemon view grant, Brain's mapping."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate.server import GateServer
from aiplatform.operations import finance_ops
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
    """An OpsService whose finance reads report whether they ran stepped up."""
    state: dict[str, Any] = {"settings": dict(ON), "kill": False, "good": set(), "spent": []}

    def read(*args: Any, stepped_up: bool = False, **_kw: Any) -> dict[str, Any]:
        if finance_ops.needs_step_up(args[-1]) and not stepped_up:  # args end with settings
            raise finance_ops.FinanceStepUpError("Confirm with your passkey to open Finance.")
        return {"view": None, "stepped_up": stepped_up}

    monkeypatch.setattr(finance_ops, "overview", read)
    monkeypatch.setattr(finance_ops, "sources", read)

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

    def ask(op: str = "finance.overview", **fields: Any) -> dict[str, Any]:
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
    assert ask("finance.sources", figure_id="net-worth")["error"] == "step_up_required"
    assert state["spent"] == []


def test_a_good_proof_opens_finance_for_five_minutes(daemon: Any) -> None:
    """One proof opens overview and sources until the grant ends, then the passkey again."""
    ask, state, clock = daemon
    state["good"].add("p1")
    assert ask(proof="p1")["result"]["stepped_up"] is True
    clock.now += VIEW_GRANT - timedelta(seconds=1)
    assert ask("finance.sources", figure_id="net-worth")["result"]["stepped_up"] is True
    assert ask(proof="p1")["ok"]  # still in the grant: the proof is not spent again
    assert state["spent"] == ["p1"]
    clock.now += timedelta(seconds=1)
    assert ask()["error"] == "step_up_required"
    assert ask(proof="p1")["error"] == "step_up_required"  # single use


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
        client.call("finance.overview", principal="owner", proof=None)
    with pytest.raises(ConflictError, match="Unknown principal") as refused:
        client.call("finance.overview", principal="owner", proof=None)
    assert not isinstance(refused.value, StepUpRequiredError)
