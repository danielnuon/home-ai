"""The release descriptor: what the Owner's passkey signs to install a release (decision 223).

The WebAuthn challenge for an install is not random: it is the SHA-256 of the descriptor's
canonical JSON, so the assertion itself says which commit the Owner approved, over which
installed commit, and when. The config applier recomputes the hash and compares it with the
challenge in the signed client data, so neither Brain nor the gate can swap the commit.
"""

import hashlib
import json
import re
import secrets
from dataclasses import asdict, dataclass
from typing import Any

from aiplatform.approval_gate.webauthn import b64url

KIND = "platform_release"
COMMIT = re.compile(r"^[0-9a-f]{40}$")
"""A full SHA-1 commit id. Short ids are refused: they can become ambiguous."""
LIFETIME = 10 * 60
"""Seconds an approval stays installable, the same as a control record's lifetime."""


class DescriptorError(ValueError):
    """A descriptor is malformed; the message names the field."""


@dataclass(frozen=True)
class ReleaseDescriptor:
    """One approved install."""

    commit: str
    from_commit: str
    """The installed commit when the Owner approved, or "" if none was recorded."""
    nonce: str
    issued_at: float
    kind: str = KIND

    def canonical(self) -> bytes:
        """The bytes that are hashed: sorted keys, no spaces."""
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":")).encode()

    def challenge(self) -> str:
        """The WebAuthn challenge for this descriptor, base64url without padding."""
        return b64url(hashlib.sha256(self.canonical()).digest())

    def to_json(self) -> dict[str, Any]:
        """As a JSON object."""
        return asdict(self)


def new_descriptor(commit: str, from_commit: str, now: float) -> ReleaseDescriptor:
    """A fresh descriptor for installing `commit` over `from_commit`.

    Args:
        commit: The full commit id to install.
        from_commit: The full id of the installed commit, or "".
        now: Seconds since the epoch.

    Returns:
        The descriptor.

    Raises:
        DescriptorError: Either id is not a full commit id.
    """
    if not COMMIT.match(commit):
        raise DescriptorError("commit must be a full 40-character commit id")
    if from_commit and not COMMIT.match(from_commit):
        raise DescriptorError("from_commit must be a full commit id or empty")
    return ReleaseDescriptor(commit, from_commit, secrets.token_hex(16), now)


def parse_descriptor(data: Any) -> ReleaseDescriptor:
    """Read a descriptor back from JSON.

    Args:
        data: The parsed JSON object.

    Returns:
        The descriptor.

    Raises:
        DescriptorError: Missing, extra or malformed fields.
    """
    fields = {"commit", "from_commit", "nonce", "issued_at", "kind"}
    if not isinstance(data, dict) or set(data) != fields:
        raise DescriptorError("descriptor fields are wrong")
    if data["kind"] != KIND:
        raise DescriptorError("not a platform release")
    try:
        descriptor = ReleaseDescriptor(
            commit=str(data["commit"]),
            from_commit=str(data["from_commit"]),
            nonce=str(data["nonce"]),
            issued_at=float(data["issued_at"]),
        )
    except (TypeError, ValueError):
        raise DescriptorError("descriptor fields are wrong") from None
    if not COMMIT.match(descriptor.commit):
        raise DescriptorError("commit must be a full 40-character commit id")
    if descriptor.from_commit and not COMMIT.match(descriptor.from_commit):
        raise DescriptorError("from_commit must be a full commit id or empty")
    if not re.fullmatch(r"[0-9a-f]{32}", descriptor.nonce):
        raise DescriptorError("nonce is malformed")
    return descriptor
