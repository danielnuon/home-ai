"""Signed control records: the only instructions the watchdog and MLX worker accept (spec 12.4).

The gate writes one JSON file per instruction into its control directory, signed with its
Ed25519 key. A reader checks, before acting: the signature against the gate's public key (pinned
root-owned at the desk), that the action is on the reader's fixed list, that the record has not
expired, and that its id has not been acted on before. A record that fails any check is moved
aside and reported, never acted on.

File format: `{"record": {...}, "signature": "<base64url>"}`, where the signature covers the
canonical JSON of `record` (sorted keys, no spaces).
"""

import base64
import json
import secrets
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

RECORD_LIFETIME = 10 * 60
"""Seconds a record stays actionable: long enough for the watchdog's next tick, no longer."""
ACTIONS = frozenset({"restart_service", "end_image_mode", "install_release"})
"""What the gate signs today (spec 7.4); 12.4's other watchdog actions arrive with Phase 8.
`install_release` goes to the config applier (C18), never to the watchdog (decision 223)."""


class RecordError(ValueError):
    """A record failed a check; the message names which."""


@dataclass(frozen=True)
class ControlRecord:
    """A verified instruction."""

    id: str
    action: str
    target: str
    issued_at: float
    expires_at: float
    detail: dict[str, Any] = field(default_factory=dict)
    """Extra signed fields for the reader, such as a release's passkey assertion."""


def _canonical(record: dict[str, Any]) -> bytes:
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def new_signing_key() -> tuple[str, str]:
    """A fresh Ed25519 key pair as (private raw base64url, public raw base64url)."""
    key = ed25519.Ed25519PrivateKey.generate()
    private = key.private_bytes(
        serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()
    )
    public = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return _b64(private), _b64(public)


def _raw(text: str) -> bytes:
    return base64.urlsafe_b64decode(text.strip() + "=" * (-len(text.strip()) % 4))


def sign_record(
    private_key: str,
    action: str,
    target: str,
    now: float,
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build and sign a record.

    Args:
        private_key: The gate's raw Ed25519 private key, base64url.
        action: One of `ACTIONS`.
        target: What it acts on, such as a service name.
        now: Seconds since the epoch.
        detail: Extra JSON fields the signature also covers; left out of the record when None.

    Returns:
        The file's JSON object.

    Raises:
        RecordError: The action is not one the gate signs.
    """
    if action not in ACTIONS:
        raise RecordError(f"{action} is not a signed action")
    record: dict[str, Any] = {
        "id": secrets.token_hex(16),
        "action": action,
        "target": target,
        "issued_at": now,
        "expires_at": now + RECORD_LIFETIME,
    }
    if detail is not None:
        record["detail"] = detail
    key = ed25519.Ed25519PrivateKey.from_private_bytes(_raw(private_key))
    return {"record": record, "signature": _b64(key.sign(_canonical(record)))}


def write_record(directory: Path, signed: dict[str, Any]) -> Path:
    """Write a signed record atomically and return its path."""
    path = directory / f"{signed['record']['id']}.json"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(signed))
    temporary.replace(path)
    return path


def verify_record(
    signed: Any, public_key: str, allowed: Iterable[str], now: float
) -> ControlRecord:
    """Check one record and return it.

    Args:
        signed: The file's parsed JSON.
        public_key: The gate's raw Ed25519 public key, base64url.
        allowed: The actions this reader may perform.
        now: Seconds since the epoch.

    Returns:
        The verified record.

    Raises:
        RecordError: Malformed, badly signed, not allowed, or expired.
    """
    if not isinstance(signed, dict) or not isinstance(signed.get("record"), dict):
        raise RecordError("malformed")
    record = signed["record"]
    try:
        key = ed25519.Ed25519PublicKey.from_public_bytes(_raw(public_key))
        key.verify(_raw(str(signed.get("signature", ""))), _canonical(record))
    except (InvalidSignature, ValueError):
        raise RecordError("bad signature") from None
    try:
        verified = ControlRecord(
            id=str(record["id"]),
            action=str(record["action"]),
            target=str(record["target"]),
            issued_at=float(record["issued_at"]),
            expires_at=float(record["expires_at"]),
            detail=dict(record.get("detail") or {}),
        )
    except (KeyError, TypeError, ValueError):
        raise RecordError("malformed") from None
    if verified.action not in set(allowed):
        raise RecordError(f"{verified.action} is not on this reader's list")
    if not verified.issued_at - 60 <= now <= verified.expires_at:
        raise RecordError("expired")
    return verified
