"""Builds a gate over an in-memory `gate.db` with a hand-moved clock."""

from dataclasses import dataclass, field
from datetime import UTC
from pathlib import Path

from aiplatform import control_records
from aiplatform.approval_gate import totp
from aiplatform.approval_gate.gate import SIGNING_KEY_NAME, Ask, Gate, GateParts
from aiplatform.approval_gate.settings import load_specs
from aiplatform.approval_gate.store import open_db
from aiplatform.approval_gate.webauthn import RelyingParty
from tests.aiplatform.conftest import RecordingAudit
from tests.aiplatform.virtual_authenticator import VirtualAuthenticator

RP = RelyingParty(rp_id="mini.tail0000.ts.net", origin="https://mini.tail0000.ts.net")
SPECS = Path(__file__).parents[2] / "config" / "settings.defaults.yaml"
BRAIN = Ask("control_center", "owner")
DESK = Ask("cli", "root")


@dataclass
class Clock:
    """Seconds since the epoch, moved by hand."""

    now: float = 1_800_000_000.0

    def __call__(self) -> float:
        """The current time."""
        return self.now


@dataclass
class World:
    """A gate and everything around it."""

    gate: Gate
    clock: Clock
    audit: RecordingAudit
    secrets: dict[str, str]
    public_key: str
    control_dir: Path
    device: VirtualAuthenticator = field(
        default_factory=lambda: VirtualAuthenticator(RP.rp_id, RP.origin)
    )

    def enroll_first_passkey(self) -> None:
        """Register `device` with a desk code, as the Owner does at the desk."""
        code = self.gate.desk_code()
        options = self.gate.registration_options()["public_key"]
        self.gate.register_passkey(self.device.create(options), "Phone", BRAIN, code)

    def proof(self) -> str:
        """A fresh passkey proof from `device`."""
        options = self.gate.step_up_options()
        result = self.gate.verify_passkey(self.device.id, self.device.get(options))
        return str(result["proof"])

    def brain(self) -> Ask:
        """Brain asking with a fresh passkey proof."""
        return Ask("control_center", "owner", self.proof())


class Secrets:
    """The gate's secrets in memory."""

    def __init__(self, values: dict[str, str]) -> None:
        """Hold `values`."""
        self.values = values

    def get(self, name: str) -> str | None:
        """The value, or None."""
        return self.values.get(name)


def build_world(control_dir: Path) -> World:
    """A gate with the TOTP secret and signing key installed, and no passkey yet."""
    private, public = control_records.new_signing_key()
    values = {totp.SECRET_NAME: totp.new_secret(), SIGNING_KEY_NAME: private}
    clock, audit = Clock(), RecordingAudit()
    gate = Gate(
        GateParts(
            db=open_db(":memory:"),
            rp=RP,
            specs=load_specs(SPECS),
            secrets=Secrets(values),
            audit=audit,
            control_dir=control_dir,
            clock=clock,
            tz=UTC,
        )
    )
    gate.enroll_totp()
    return World(gate, clock, audit, values, public, control_dir)
