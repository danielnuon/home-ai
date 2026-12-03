"""Passkeys, the desk code and TOTP (spec 7.4; 24.1 Phase 4 exit criteria; 25.1 Approval)."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from aiplatform.approval_gate import totp
from aiplatform.approval_gate.gate import Ask, GateError
from tests.aiplatform.gate_fixtures import BRAIN, RP, World, build_world
from tests.aiplatform.virtual_authenticator import VirtualAuthenticator


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    """A fresh gate with no passkey."""
    yield build_world(tmp_path)


def test_first_passkey_needs_the_desk_code(world: World) -> None:
    """Exit criterion: the first passkey enrolls only with a valid one-time desk code."""
    options = world.gate.registration_options()
    assert options["needs_desk_code"] is True
    answer = world.device.create(options["public_key"])
    with pytest.raises(GateError, match="desk"):
        world.gate.register_passkey(answer, "Phone", BRAIN, None)
    with pytest.raises(GateError, match="wrong, used or expired"):
        world.gate.register_passkey(answer, "Phone", BRAIN, "AAAA-BBBB-CCCC")
    world.enroll_first_passkey()
    assert [p["label"] for p in world.gate.state()["passkeys"]] == ["Phone"]


def test_desk_code_works_once_and_expires(world: World) -> None:
    """A desk code is single-use and lasts 15 minutes."""
    code = world.gate.desk_code()
    world.clock.now += 15 * 60 + 1
    answer = world.device.create(world.gate.registration_options()["public_key"])
    with pytest.raises(GateError, match="expired"):
        world.gate.register_passkey(answer, "Phone", BRAIN, code)


def test_second_passkey_needs_a_step_up_not_a_desk_code(world: World) -> None:
    """Once a passkey exists, adding another needs a passkey step-up."""
    world.enroll_first_passkey()
    key = VirtualAuthenticator(RP.rp_id, RP.origin, credential_id=b"hardware-key")
    answer = key.create(world.gate.registration_options()["public_key"])
    with pytest.raises(GateError, match="step-up"):
        world.gate.register_passkey(answer, "Key", BRAIN, world.gate.desk_code())
    answer = key.create(world.gate.registration_options()["public_key"])
    world.gate.register_passkey(answer, "Key", world.brain())
    assert len(world.gate.state()["passkeys"]) == 2


def test_replayed_assertion_is_refused(world: World) -> None:
    """25.1 Control Center: a replayed passkey assertion is refused."""
    world.enroll_first_passkey()
    answer = world.device.get(world.gate.step_up_options())
    world.gate.verify_passkey(world.device.id, answer)
    with pytest.raises(GateError, match="already used"):
        world.gate.verify_passkey(world.device.id, answer)


def test_wrong_origin_and_bad_signature_are_refused(world: World) -> None:
    """An assertion from another site, or signed by another key, is refused."""
    world.enroll_first_passkey()
    answer = world.device.get(world.gate.step_up_options(), origin="https://evil.example")
    with pytest.raises(GateError, match="origin"):
        world.gate.verify_passkey(world.device.id, answer)
    impostor = VirtualAuthenticator(RP.rp_id, RP.origin, credential_id=world.device.credential_id)
    impostor.count = 50
    with pytest.raises(GateError, match="signature"):
        world.gate.verify_passkey(world.device.id, impostor.get(world.gate.step_up_options()))


def test_sign_count_must_move_forward(world: World) -> None:
    """A sign count that does not increase suggests a cloned passkey and is refused."""
    world.enroll_first_passkey()
    world.proof()
    world.device.count -= 1
    with pytest.raises(GateError, match="cloned"):
        world.gate.verify_passkey(world.device.id, world.device.get(world.gate.step_up_options()))


def test_proof_is_single_use_and_short_lived(world: World) -> None:
    """A proof works once, and not after two minutes."""
    world.enroll_first_passkey()
    proof = world.proof()
    world.gate.stop(None, BRAIN)
    world.gate.resume(None, Ask("control_center", "owner", proof))
    world.gate.stop(None, BRAIN)
    with pytest.raises(GateError, match="already used"):
        world.gate.resume(None, Ask("control_center", "owner", proof))
    late = world.proof()
    world.clock.now += 121
    with pytest.raises(GateError):
        world.gate.resume(None, Ask("control_center", "owner", late))


def test_totp_codes_work_once_and_lock_after_five_failures(world: World) -> None:
    """25.1 Approval: wrong or reused TOTP code; lockout after 5 failures, with an alert."""
    secret = world.secrets[totp.SECRET_NAME]
    code = totp.code_at(secret, int(world.clock.now // 30))
    world.gate.stop(None, BRAIN)
    world.gate.resume(None, Ask("discord", "owner", code))
    world.gate.stop(None, BRAIN)
    with pytest.raises(GateError, match="reused"):
        world.gate.resume(None, Ask("discord", "owner", code))
    for _ in range(4):
        with pytest.raises(GateError, match="wrong"):
            world.gate.resume(None, Ask("discord", "owner", "000000"))
    assert any(e["event"] == "alert" for e in world.audit.events)
    world.clock.now += 30
    fresh = totp.code_at(secret, int(world.clock.now // 30))
    with pytest.raises(GateError, match="locked"):
        world.gate.resume(None, Ask("discord", "owner", fresh))
    world.clock.now += 15 * 60
    fresh = totp.code_at(secret, int(world.clock.now // 30))
    world.gate.resume(None, Ask("discord", "owner", fresh))


def test_totp_matches_the_rfc_6238_vector() -> None:
    """The code generator matches RFC 6238's SHA-1 test vector at T = 59."""
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # base32 of "12345678901234567890"
    assert totp.code_at(secret, 59 // 30) == "287082"


def test_desk_reset_forgets_every_factor(world: World) -> None:
    """`aigate step-up reset` clears passkeys and the authenticator."""
    world.enroll_first_passkey()
    world.gate.reset_step_up()
    state = world.gate.state()
    assert state["passkeys"] == []
    assert state["totp_enrolled"] is False
