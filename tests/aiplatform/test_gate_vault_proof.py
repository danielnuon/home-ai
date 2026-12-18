"""The vault service spends vault view proofs (decision for aivault)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from aiplatform.approval_gate.server import GateServer
from tests.aiplatform.gate_fixtures import World, build_world

PURPOSE_VAULT = "restricted_view:vault"
PURPOSE_FINANCE = "restricted_view:finance"
PURPOSE_IMPORT = "restricted_write:finance_import"


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A gate with the Owner's passkey enrolled."""
    world = build_world(tmp_path)
    world.enroll_first_passkey()
    yield world


def _as(world: World, account: str) -> Any:
    server = GateServer(world.gate, lambda _uid: account)
    return lambda op, **fields: server.handle(0, {"op": op, **fields})


def test_aivault_redeems_vault_proof(world: World) -> None:
    """Aivault redeems restricted_view:vault with a real proof."""
    proof = world.proof()
    answer = _as(world, "aivault")("redeem_view_proof", purpose=PURPOSE_VAULT, proof=proof)
    assert answer == {"ok": True, "result": None}


def test_aivault_cannot_reuse_vault_proof(world: World) -> None:
    """The same proof again is refused (step_up_required): proofs are single use."""
    proof = world.proof()
    _as(world, "aivault")("redeem_view_proof", purpose=PURPOSE_VAULT, proof=proof)
    again = _as(world, "aivault")("redeem_view_proof", purpose=PURPOSE_VAULT, proof=proof)
    assert again["ok"] is False and again["error"] == "step_up_required"


def test_aivault_cannot_redeem_finance_proof(world: World) -> None:
    """Aivault with restricted_view:finance is refused with denied."""
    proof = world.proof()
    answer = _as(world, "aivault")("redeem_view_proof", purpose=PURPOSE_FINANCE, proof=proof)
    assert answer["ok"] is False and answer["error"] == "denied"


def test_aivault_cannot_redeem_finance_import_proof(world: World) -> None:
    """Aivault with restricted_write:finance_import is refused with denied."""
    proof = world.proof()
    answer = _as(world, "aivault")("redeem_view_proof", purpose=PURPOSE_IMPORT, proof=proof)
    assert answer["ok"] is False and answer["error"] == "denied"


def test_aiportal_aitools_cannot_redeem_vault_proof(world: World) -> None:
    """Aiportal and aitools still can't redeem restricted_view:vault (denied)."""
    proof = world.proof()
    for account in ("aiportal", "aitools"):
        answer = _as(world, account)("redeem_view_proof", purpose=PURPOSE_VAULT, proof=proof)
        assert answer == {"ok": False, "error": "denied"}


def test_aivault_kill_switch_but_not_settings_or_decide(world: World) -> None:
    """Aivault may call kill_switch; it may not call settings or decide (denied)."""
    assert _as(world, "aivault")("kill_switch")["ok"] is True
    assert _as(world, "aivault")("settings")["error"] == "denied"
    assert _as(world, "aivault")("decide", id="x")["error"] == "denied"
