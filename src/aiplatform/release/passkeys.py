"""The applier's own copy of the Owner's passkeys, and its own check of an install approval.

The gate keeps passkeys in `gate.db`, which the `aigate` account can write. If the applier
trusted that table, a compromised gate could add a key of its own and approve any release. So
the public keys the applier accepts are copied at the desk, as root, into
`/etc/aiplatform/release-passkeys.json` (root:wheel 644), with the relying party they belong to
(decision 225). A passkey added later in Brain works for everything else at once, and for
installs after `sudo aiapply pin-passkeys`.
"""

import hmac
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aiplatform.approval_gate import webauthn
from aiplatform.release.descriptor import (
    LIFETIME,
    DescriptorError,
    ReleaseDescriptor,
    parse_descriptor,
)

PINNED_PATH = Path("/etc/aiplatform/release-passkeys.json")


class ApprovalError(ValueError):
    """An install approval failed a check; the message is safe to show the Owner."""


@dataclass(frozen=True)
class PinnedKey:
    """One pinned passkey."""

    credential_id: str
    public_key: bytes
    algorithm: int
    label: str


@dataclass(frozen=True)
class Pinned:
    """The pinned passkeys and the relying party they answer for."""

    rp_id: str
    origin: str
    keys: dict[str, PinnedKey]


def read_gate_passkeys(db_path: Path) -> list[PinnedKey]:
    """Every passkey in the gate's database, opened read-only.

    Args:
        db_path: `gate.db`.

    Returns:
        The passkeys, oldest first.
    """
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = db.execute(
            "SELECT credential_id, public_key, algorithm, label FROM passkeys ORDER BY created"
        ).fetchall()
    finally:
        db.close()
    return [PinnedKey(str(r[0]), bytes(r[1]), int(r[2]), str(r[3])) for r in rows]


def write_pinned(path: Path, rp_id: str, keys: list[PinnedKey], now: float) -> None:
    """Write the pinned file atomically, readable by all, writable by its owner only."""
    data = {
        "rp_id": rp_id,
        "origin": f"https://{rp_id}",
        "pinned_at": now,
        "passkeys": [
            {
                "credential_id": k.credential_id,
                "public_key": webauthn.b64url(k.public_key),
                "algorithm": k.algorithm,
                "label": k.label,
            }
            for k in keys
        ],
    }
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    temporary.chmod(0o644)
    temporary.replace(path)


def load_pinned(path: Path) -> Pinned:
    """Read the pinned file.

    Args:
        path: The pinned file.

    Returns:
        The pinned keys.

    Raises:
        ApprovalError: Missing or malformed.
    """
    try:
        data = json.loads(path.read_text())
        keys = {
            str(k["credential_id"]): PinnedKey(
                str(k["credential_id"]),
                webauthn.b64url_decode(str(k["public_key"])),
                int(k["algorithm"]),
                str(k.get("label", "")),
            )
            for k in data["passkeys"]
        }
        return Pinned(str(data["rp_id"]), str(data["origin"]), keys)
    except (OSError, ValueError, KeyError, TypeError, webauthn.WebAuthnError):
        raise ApprovalError(
            "No passkeys are pinned for installs yet. At the desk: sudo aiapply pin-passkeys"
        ) from None


def verify_approval(detail: dict[str, Any], pinned: Pinned, now: float) -> ReleaseDescriptor:
    """Check an install approval end to end, without trusting the gate.

    Args:
        detail: The control record's `detail`: `descriptor`, `credential_id` and `assertion`.
        pinned: The pinned passkeys.
        now: Seconds since the epoch.

    Returns:
        The approved descriptor.

    Raises:
        ApprovalError: Any check failed.
    """
    try:
        descriptor = parse_descriptor(detail.get("descriptor"))
    except DescriptorError as error:
        raise ApprovalError(f"The approval is malformed: {error}.") from None
    key = pinned.keys.get(str(detail.get("credential_id", "")))
    if key is None:
        raise ApprovalError(
            "That passkey is not pinned for installs. At the desk: sudo aiapply pin-passkeys"
        )
    assertion = detail.get("assertion")
    if not isinstance(assertion, dict):
        raise ApprovalError("The approval carries no passkey assertion.")
    rp = webauthn.RelyingParty(pinned.rp_id, pinned.origin)
    try:
        signed_challenge = webauthn.assertion_challenge(assertion, rp)
        if not hmac.compare_digest(signed_challenge, descriptor.challenge()):
            raise ApprovalError("The passkey signed a different release.")
        webauthn.verify_assertion(
            assertion, rp, webauthn.StoredCredential(key.public_key, key.algorithm, 0)
        )
    except webauthn.WebAuthnError as error:
        raise ApprovalError(f"The passkey assertion was refused: {error}.") from None
    if not descriptor.issued_at - 60 <= now <= descriptor.issued_at + LIFETIME:
        raise ApprovalError("The approval expired. Tap Install again.")
    return descriptor
