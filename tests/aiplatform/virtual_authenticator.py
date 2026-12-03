"""A virtual WebAuthn authenticator for tests (spec 24.4, OI-10: "Virtual WebAuthn authenticator").

It makes real P-256 keys and real signatures, and builds the same CBOR and client data a browser
would, so the gate's checks run unchanged against it.
"""

import hashlib
import json
import struct
from dataclasses import dataclass, field
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from aiplatform.approval_gate.webauthn import b64url


def cbor(value: Any) -> bytes:
    """Encode ints, bytes, str, lists and dicts as CBOR."""
    if isinstance(value, bool) or value is None:
        return bytes([{False: 0xF4, True: 0xF5, None: 0xF6}[value]])
    if isinstance(value, int):
        return _head(0, value) if value >= 0 else _head(1, -1 - value)
    if isinstance(value, bytes):
        return _head(2, len(value)) + value
    if isinstance(value, str):
        raw = value.encode()
        return _head(3, len(raw)) + raw
    if isinstance(value, list):
        return _head(4, len(value)) + b"".join(cbor(v) for v in value)
    return _head(5, len(value)) + b"".join(cbor(k) + cbor(v) for k, v in value.items())


def _head(major: int, n: int) -> bytes:
    if n < 24:
        return bytes([major << 5 | n])
    for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
        if n < 1 << (8 * size):
            return bytes([major << 5 | info]) + n.to_bytes(size, "big")
    raise ValueError(n)


@dataclass
class VirtualAuthenticator:
    """One passkey on one virtual device."""

    rp_id: str
    origin: str
    key: ec.EllipticCurvePrivateKey = field(
        default_factory=lambda: ec.generate_private_key(ec.SECP256R1())
    )
    credential_id: bytes = b"virtual-credential-1"
    count: int = 0
    flags: int = 0x45  # UP | UV | AT

    def _client_data(self, kind: str, challenge: str, origin: str | None = None) -> bytes:
        return json.dumps(
            {"type": kind, "challenge": challenge, "origin": origin or self.origin}
        ).encode()

    def _auth_data(self, flags: int, extra: bytes = b"") -> bytes:
        rp_hash = hashlib.sha256(self.rp_id.encode()).digest()
        return rp_hash + bytes([flags]) + struct.pack(">I", self.count) + extra

    def create(self, options: dict[str, Any], origin: str | None = None) -> dict[str, str]:
        """Answer `navigator.credentials.create` options."""
        numbers = self.key.public_key().public_numbers()
        cose = {
            1: 2,
            3: -7,
            -1: 1,
            -2: numbers.x.to_bytes(32, "big"),
            -3: numbers.y.to_bytes(32, "big"),
        }
        attested = (
            bytes(16) + struct.pack(">H", len(self.credential_id)) + self.credential_id + cbor(cose)
        )
        auth = self._auth_data(self.flags, attested)
        return {
            "clientDataJSON": b64url(
                self._client_data("webauthn.create", options["challenge"], origin)
            ),
            "attestationObject": b64url(cbor({"fmt": "none", "attStmt": {}, "authData": auth})),
        }

    def get(self, options: dict[str, Any], origin: str | None = None) -> dict[str, str]:
        """Answer `navigator.credentials.get` options, counting up like a real device."""
        self.count += 1
        client = self._client_data("webauthn.get", options["challenge"], origin)
        auth = self._auth_data(self.flags & ~0x40)
        signature = self.key.sign(auth + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {
            "clientDataJSON": b64url(client),
            "authenticatorData": b64url(auth),
            "signature": b64url(signature),
        }

    @property
    def id(self) -> str:
        """The credential id as the gate stores it."""
        return b64url(self.credential_id)
