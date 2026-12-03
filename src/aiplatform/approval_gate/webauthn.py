"""Passkey checks done by the gate itself (spec 7.4, 10.13): registration and assertions.

The gate stores only public keys and verifies every assertion. Brain passes the browser's
answer through untouched, so a compromised Brain cannot mint a step-up without the Owner's
authenticator. What is checked, per the WebAuthn Level 3 verification steps:

- the client data's type, its challenge (one the gate issued, unused and unexpired; the caller
  consumes it), and its origin, which must be Brain's tailnet HTTPS origin exactly;
- the authenticator data's RP ID hash, and the user-present and user-verified flags;
- for an assertion: the signature over `authenticatorData || SHA-256(clientDataJSON)` with the
  stored key, and a sign count that moves forward (a count that goes back suggests a clone).

Attestation is not verified: the gate asks for `attestation: "none"`, because the first passkey
is bound to the Owner by the one-time desk code instead (spec 24.1, Phase 4).
"""

import base64
import hashlib
import json
import struct
from dataclasses import dataclass
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa

from aiplatform.approval_gate import cbor

ES256, EDDSA, RS256 = -7, -8, -257
ALGORITHMS = (ES256, EDDSA, RS256)
FLAG_UP, FLAG_UV, FLAG_AT = 0x01, 0x04, 0x40


class WebAuthnError(ValueError):
    """A registration or assertion failed a check; the message names which."""


@dataclass(frozen=True)
class RelyingParty:
    """Who the passkeys are for: Brain's tailnet host name and its HTTPS origin."""

    rp_id: str
    origin: str
    name: str = "Brain"


@dataclass(frozen=True)
class NewCredential:
    """A registered passkey, ready to store."""

    credential_id: str
    public_key: bytes
    """SubjectPublicKeyInfo DER."""
    algorithm: int
    sign_count: int


@dataclass(frozen=True)
class StoredCredential:
    """What the gate keeps for a passkey."""

    public_key: bytes
    algorithm: int
    sign_count: int


def b64url_decode(text: str) -> bytes:
    """Decode unpadded base64url, as WebAuthn JSON uses.

    Args:
        text: Unpadded base64url text.

    Returns:
        The bytes.

    Raises:
        WebAuthnError: The text is not base64url.
    """
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, TypeError):
        raise WebAuthnError("field is not base64url") from None


def b64url(data: bytes) -> str:
    """Encode bytes as unpadded base64url."""
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def creation_options(rp: RelyingParty, challenge: str, existing: list[str]) -> dict[str, Any]:
    """`PublicKeyCredentialCreationOptions` as JSON for `navigator.credentials.create`."""
    return {
        "challenge": challenge,
        "rp": {"id": rp.rp_id, "name": rp.name},
        "user": {"id": b64url(b"owner"), "name": "owner", "displayName": "Owner"},
        "pubKeyCredParams": [{"type": "public-key", "alg": alg} for alg in ALGORITHMS],
        "authenticatorSelection": {"userVerification": "required", "residentKey": "preferred"},
        "attestation": "none",
        "excludeCredentials": [{"type": "public-key", "id": cid} for cid in existing],
        "timeout": 120_000,
    }


def request_options(rp: RelyingParty, challenge: str, allowed: list[str]) -> dict[str, Any]:
    """`PublicKeyCredentialRequestOptions` as JSON for `navigator.credentials.get`."""
    return {
        "challenge": challenge,
        "rpId": rp.rp_id,
        "allowCredentials": [{"type": "public-key", "id": cid} for cid in allowed],
        "userVerification": "required",
        "timeout": 120_000,
    }


def client_challenge(client_data_json: bytes, expected_type: str, rp: RelyingParty) -> str:
    """Check the client data's type and origin and return the challenge it signed.

    Args:
        client_data_json: The raw client data.
        expected_type: `webauthn.create` or `webauthn.get`.
        rp: Brain's relying party.

    Returns:
        The challenge it signed.

    Raises:
        WebAuthnError: Wrong type or origin, or the client data is not JSON.
    """
    try:
        data = json.loads(client_data_json)
    except ValueError:
        raise WebAuthnError("client data is not JSON") from None
    if not isinstance(data, dict) or data.get("type") != expected_type:
        raise WebAuthnError("wrong client data type")
    if data.get("origin") != rp.origin or data.get("crossOrigin") is True:
        raise WebAuthnError("wrong origin")
    challenge = data.get("challenge")
    if not isinstance(challenge, str):
        raise WebAuthnError("no challenge")
    return challenge


def _auth_data(raw: bytes, rp: RelyingParty) -> tuple[int, int]:
    if len(raw) < 37:
        raise WebAuthnError("authenticator data too short")
    if raw[:32] != hashlib.sha256(rp.rp_id.encode()).digest():
        raise WebAuthnError("wrong relying party")
    flags = raw[32]
    if not flags & FLAG_UP or not flags & FLAG_UV:
        raise WebAuthnError("user not present and verified")
    (count,) = struct.unpack(">I", raw[33:37])
    return flags, count


def verify_registration(response: dict[str, Any], rp: RelyingParty) -> tuple[str, NewCredential]:
    """Check a `navigator.credentials.create` answer and extract the new passkey.

    Args:
        response: `{"clientDataJSON", "attestationObject"}`, both base64url.
        rp: Brain's relying party.

    Returns:
        The challenge it answered (for the caller to consume) and the credential.

    Raises:
        WebAuthnError: Any check failed.
    """
    client_data = b64url_decode(str(response.get("clientDataJSON", "")))
    challenge = client_challenge(client_data, "webauthn.create", rp)
    try:
        attestation = cbor.decode(b64url_decode(str(response.get("attestationObject", ""))))
    except cbor.CborError as error:
        raise WebAuthnError(f"attestation object: {error}") from None
    auth = attestation.get("authData") if isinstance(attestation, dict) else None
    if not isinstance(auth, bytes):
        raise WebAuthnError("no authenticator data")
    flags, count = _auth_data(auth, rp)
    if not flags & FLAG_AT or len(auth) < 55:
        raise WebAuthnError("no attested credential")
    (id_length,) = struct.unpack(">H", auth[53:55])
    credential_id = auth[55 : 55 + id_length]
    try:
        cose, _ = cbor.decode_prefix(auth, 55 + id_length)
    except cbor.CborError as error:
        raise WebAuthnError(f"credential key: {error}") from None
    algorithm, public_key = cose_to_spki(cose)
    return challenge, NewCredential(b64url(credential_id), public_key, algorithm, count)


def cose_to_spki(cose: Any) -> tuple[int, bytes]:
    """Turn a COSE public key into its algorithm and SubjectPublicKeyInfo DER.

    Args:
        cose: The decoded COSE key.

    Returns:
        The algorithm and the key's SubjectPublicKeyInfo DER.

    Raises:
        WebAuthnError: The key type, curve or algorithm is not one the gate accepts.
    """
    if not isinstance(cose, dict):
        raise WebAuthnError("credential key is not a map")
    kty, alg = cose.get(1), cose.get(3)
    try:
        key = _cose_key(kty, alg, cose)
    except (KeyError, TypeError, ValueError):
        raise WebAuthnError("malformed credential key") from None
    if key is None:
        raise WebAuthnError("unsupported key type or algorithm")
    der = key.public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return int(str(alg)), der


def _cose_key(
    kty: Any, alg: Any, cose: dict[Any, Any]
) -> ec.EllipticCurvePublicKey | ed25519.Ed25519PublicKey | rsa.RSAPublicKey | None:
    if kty == 2 and alg == ES256 and cose.get(-1) == 1:
        point = b"\x04" + cose[-2] + cose[-3]
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
    if kty == 1 and alg == EDDSA and cose.get(-1) == 6:
        return ed25519.Ed25519PublicKey.from_public_bytes(cose[-2])
    if kty == 3 and alg == RS256:
        e, n = int.from_bytes(cose[-2], "big"), int.from_bytes(cose[-1], "big")
        return rsa.RSAPublicNumbers(e, n).public_key()
    return None


def assertion_challenge(response: dict[str, Any], rp: RelyingParty) -> str:
    """The challenge an assertion claims to answer, after checking type and origin.

    Args:
        response: The browser's WebAuthn `response` object.
        rp: Brain's relying party.

    Returns:
        The challenge.

    Raises:
        WebAuthnError: Wrong type or origin.
    """  # noqa: DOC502 raised by client_challenge
    return client_challenge(
        b64url_decode(str(response.get("clientDataJSON", ""))), "webauthn.get", rp
    )


def verify_assertion(response: dict[str, Any], rp: RelyingParty, stored: StoredCredential) -> int:
    """Check a `navigator.credentials.get` answer against a stored passkey.

    Args:
        response: `{"clientDataJSON", "authenticatorData", "signature"}`, base64url.
        rp: Brain's relying party.
        stored: The passkey the assertion names.

    Returns:
        The new sign count, for the caller to store.

    Raises:
        WebAuthnError: Any check failed.
    """
    client_data = b64url_decode(str(response.get("clientDataJSON", "")))
    client_challenge(client_data, "webauthn.get", rp)
    auth = b64url_decode(str(response.get("authenticatorData", "")))
    _flags, count = _auth_data(auth, rp)
    signature = b64url_decode(str(response.get("signature", "")))
    signed = auth + hashlib.sha256(client_data).digest()
    _verify_signature(stored, signature, signed)
    if (count or stored.sign_count) and count <= stored.sign_count:
        raise WebAuthnError("sign count did not increase; the passkey may be cloned")
    return count


def _verify_signature(stored: StoredCredential, signature: bytes, signed: bytes) -> None:
    key = serialization.load_der_public_key(stored.public_key)
    try:
        if stored.algorithm == ES256 and isinstance(key, ec.EllipticCurvePublicKey):
            key.verify(signature, signed, ec.ECDSA(hashes.SHA256()))
        elif stored.algorithm == EDDSA and isinstance(key, ed25519.Ed25519PublicKey):
            key.verify(signature, signed)
        elif stored.algorithm == RS256 and isinstance(key, rsa.RSAPublicKey):
            key.verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())
        else:
            raise WebAuthnError("stored key does not match its algorithm")
    except InvalidSignature:
        raise WebAuthnError("bad signature") from None
