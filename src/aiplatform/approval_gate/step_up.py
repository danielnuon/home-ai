"""Step-ups: passkey challenges, the one-time desk code, and the proofs Brain carries.

A step-up proves the Owner is present right now (spec 7.4). The gate issues a challenge, the
Owner's authenticator signs it, the gate checks the signature itself and answers with a proof:
a random token, stored only as its hash, good once and for two minutes. A gated request carries
the proof and the gate consumes it.

The first passkey has no earlier passkey to vouch for it, so it enrolls only with a one-time desk
code that `aigate desk-code` prints at the Mac (spec 24.1, Phase 4; OI-10). Later passkeys need
a passkey step-up. Losing every factor is recovered at the desk (`aigate step-up reset`).
"""

import json
import secrets
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

from aiplatform.approval_gate import webauthn
from aiplatform.approval_gate.canonical import token_hash
from aiplatform.approval_gate.totp import TotpResult, TotpVerifier
from aiplatform.release.descriptor import ReleaseDescriptor, parse_descriptor

ProofKind = Literal["passkey", "totp", "desk"]

CHALLENGE_SECONDS = 120
PROOF_SECONDS = 120
DESK_CODE_SECONDS = 15 * 60
DESK_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
"""No 0/O or 1/I/L, so the code reads cleanly off the Mac's screen."""


class StepUpError(Exception):
    """A step-up, registration or proof was refused; the message is safe to show the Owner."""


@dataclass(frozen=True)
class PasskeyInfo:
    """A passkey as listed to the Owner: never its key."""

    credential_id: str
    label: str
    created: float
    last_used: float | None


class StepUpDesk:
    """Challenges, passkeys, desk codes and proofs over `gate.db`. The caller serializes access."""

    def __init__(
        self, db: sqlite3.Connection, rp: webauthn.RelyingParty, clock: Callable[[], float]
    ) -> None:
        """Keep state in `db`; passkeys are for `rp`; `clock` gives seconds since the epoch."""
        self._db = db
        self.rp = rp
        self._clock = clock
        self.totp = TotpVerifier(db)

    # Challenges and proofs ----------------------------------------------------------------

    def _new_challenge(self, purpose: str) -> str:
        now = self._clock()
        self._db.execute("DELETE FROM challenges WHERE expires_at < ?", (now,))
        challenge = webauthn.b64url(secrets.token_bytes(32))
        self._db.execute(
            "INSERT INTO challenges VALUES (?, ?, ?)", (challenge, purpose, now + CHALLENGE_SECONDS)
        )
        return challenge

    def _consume_challenge(self, challenge: str, purpose: str) -> None:
        row = self._db.execute(
            "DELETE FROM challenges WHERE challenge = ? AND purpose = ? RETURNING expires_at",
            (challenge, purpose),
        ).fetchone()
        if row is None or row["expires_at"] < self._clock():
            raise StepUpError("That passkey request expired or was already used. Try again.")

    def issue_proof(self, kind: ProofKind) -> tuple[str, float]:
        """A fresh single-use proof of `kind` and when it expires."""
        proof = secrets.token_urlsafe(32)
        expires_at = self._clock() + PROOF_SECONDS
        self._db.execute(
            "INSERT INTO proofs VALUES (?, ?, ?)", (token_hash(proof), kind, expires_at)
        )
        return proof, expires_at

    def consume_proof(self, proof: str | None, kinds: Iterable[ProofKind]) -> ProofKind:
        """Use up a proof of one of `kinds`, or refuse.

        Args:
            proof: The proof the request carried, if any.
            kinds: The proof kinds this request accepts.

        Returns:
            The kind of proof that was used.

        Raises:
            StepUpError: No proof, an unknown, used or expired one, or the wrong kind.
        """
        if not proof:
            raise StepUpError("This needs a step-up.")
        row = self._db.execute(
            "DELETE FROM proofs WHERE proof_hash = ? RETURNING kind, expires_at",
            (token_hash(proof),),
        ).fetchone()
        if row is None or row["expires_at"] < self._clock() or row["kind"] not in set(kinds):
            raise StepUpError("That step-up expired or was already used. Try again.")
        kind: ProofKind = row["kind"]
        return kind

    # Passkey step-up ----------------------------------------------------------------------

    def step_up_options(self) -> dict[str, Any]:
        """A fresh challenge and the request options for `navigator.credentials.get`.

        Returns:
            The WebAuthn request options with a fresh challenge.

        Raises:
            StepUpError: No passkey is registered yet.
        """
        allowed = [p.credential_id for p in self.passkeys()]
        if not allowed:
            raise StepUpError("No passkey is registered yet. Add the first one at the desk.")
        return webauthn.request_options(self.rp, self._new_challenge("step_up"), allowed)

    def verify_passkey(self, credential_id: str, response: dict[str, Any]) -> tuple[str, float]:
        """Check a passkey assertion and issue a passkey proof.

        The challenge is consumed before the signature is checked, so an assertion can never be
        replayed, even one that failed.

        Args:
            credential_id: The passkey the browser used.
            response: The assertion's `response` object.

        Returns:
            The proof and its expiry.

        Raises:
            StepUpError: The challenge, passkey or assertion was refused.
        """
        try:
            challenge = webauthn.assertion_challenge(response, self.rp)
        except webauthn.WebAuthnError as error:
            raise StepUpError(f"The passkey answer was refused: {error}.") from None
        self._consume_challenge(challenge, "step_up")
        self._check_assertion(credential_id, response)
        return self.issue_proof("passkey")

    def _check_assertion(self, credential_id: str, response: dict[str, Any]) -> None:
        """Verify an assertion with the stored key and move its sign count forward."""
        row = self._db.execute(
            "SELECT * FROM passkeys WHERE credential_id = ?", (credential_id,)
        ).fetchone()
        if row is None:
            raise StepUpError("That passkey is not registered.")
        stored = webauthn.StoredCredential(row["public_key"], row["algorithm"], row["sign_count"])
        try:
            count = webauthn.verify_assertion(response, self.rp, stored)
        except webauthn.WebAuthnError as error:
            raise StepUpError(f"The passkey answer was refused: {error}.") from None
        self._db.execute(
            "UPDATE passkeys SET sign_count = ?, last_used = ? WHERE credential_id = ?",
            (count, self._clock(), credential_id),
        )

    # Release approvals (decision 225) -----------------------------------------------------

    def release_options(self, descriptor: ReleaseDescriptor) -> dict[str, Any]:
        """Request options whose challenge is the release descriptor's hash.

        The descriptor is kept with the challenge, so the answer can only approve this release.

        Args:
            descriptor: The release the Owner is about to approve.

        Returns:
            The WebAuthn request options.

        Raises:
            StepUpError: No passkey is registered yet.
        """
        allowed = [p.credential_id for p in self.passkeys()]
        if not allowed:
            raise StepUpError("No passkey is registered yet. Add the first one at the desk.")
        now = self._clock()
        self._db.execute("DELETE FROM release_challenges WHERE expires_at < ?", (now,))
        challenge = descriptor.challenge()
        self._db.execute(
            "INSERT OR REPLACE INTO release_challenges VALUES (?, ?, ?)",
            (challenge, descriptor.canonical().decode(), now + CHALLENGE_SECONDS),
        )
        return webauthn.request_options(self.rp, challenge, allowed)

    def verify_release(self, credential_id: str, response: dict[str, Any]) -> ReleaseDescriptor:
        """Check a passkey assertion over a release challenge and return what it approved.

        Args:
            credential_id: The passkey the browser used.
            response: The assertion's `response` object.

        Returns:
            The approved release descriptor.

        Raises:
            StepUpError: The challenge, passkey or assertion was refused.
        """
        try:
            challenge = webauthn.assertion_challenge(response, self.rp)
        except webauthn.WebAuthnError as error:
            raise StepUpError(f"The passkey answer was refused: {error}.") from None
        row = self._db.execute(
            "DELETE FROM release_challenges WHERE challenge = ? RETURNING descriptor_json, "
            "expires_at",
            (challenge,),
        ).fetchone()
        if row is None or row["expires_at"] < self._clock():
            raise StepUpError("That passkey request expired or was already used. Try again.")
        descriptor = parse_descriptor(json.loads(row["descriptor_json"]))
        self._check_assertion(credential_id, response)
        return descriptor

    def verify_totp(self, secret: str, code: str) -> tuple[TotpResult, tuple[str, float] | None]:
        """Check an authenticator code and, when it passes, issue a TOTP proof."""
        result = self.totp.check(secret, code, self._clock())
        return result, (self.issue_proof("totp") if result.ok else None)

    # Passkey registration -----------------------------------------------------------------

    def passkeys(self) -> list[PasskeyInfo]:
        """Every registered passkey, oldest first."""
        rows = self._db.execute(
            "SELECT credential_id, label, created, last_used FROM passkeys ORDER BY created"
        ).fetchall()
        return [PasskeyInfo(**dict(row)) for row in rows]

    def registration_options(self) -> dict[str, Any]:
        """A fresh challenge and the options for `navigator.credentials.create`."""
        existing = [p.credential_id for p in self.passkeys()]
        return webauthn.creation_options(self.rp, self._new_challenge("register"), existing)

    def register(
        self, response: dict[str, Any], label: str, *, desk_code: str | None, proof: str | None
    ) -> PasskeyInfo:
        """Register a passkey: the first with the desk code, any later one with a step-up.

        Args:
            response: The `navigator.credentials.create` answer's `response` object.
            label: The Owner's name for the device.
            desk_code: The one-time code from `aigate desk-code`; only for the first passkey.
            proof: A passkey proof; needed when a passkey already exists.

        Returns:
            The new passkey.

        Raises:
            StepUpError: Not authorized, or the registration failed a check.
        """
        if self.passkeys():
            self.consume_proof(proof, ["passkey", "desk"])
        else:
            self._consume_desk_code(desk_code)
        try:
            challenge, credential = webauthn.verify_registration(response, self.rp)
        except webauthn.WebAuthnError as error:
            raise StepUpError(f"The passkey could not be registered: {error}.") from None
        self._consume_challenge(challenge, "register")
        now = self._clock()
        try:
            self._db.execute(
                "INSERT INTO passkeys VALUES (?, ?, ?, ?, ?, ?, NULL)",
                (
                    credential.credential_id,
                    credential.public_key,
                    credential.algorithm,
                    credential.sign_count,
                    label.strip()[:60] or "Passkey",
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            raise StepUpError("That passkey is already registered.") from None
        return PasskeyInfo(credential.credential_id, label.strip()[:60] or "Passkey", now, None)

    def remove_passkey(self, credential_id: str, proof: str | None) -> None:
        """Remove a passkey behind a step-up.

        Args:
            credential_id: The passkey's credential id.
            proof: The proof the request carried, if any.

        Raises:
            StepUpError: No valid proof, or no such passkey.
        """
        self.consume_proof(proof, ["passkey", "desk"])
        deleted = self._db.execute(
            "DELETE FROM passkeys WHERE credential_id = ?", (credential_id,)
        ).rowcount
        if not deleted:
            raise StepUpError("That passkey is not registered.")

    # The desk -----------------------------------------------------------------------------

    def new_desk_code(self) -> str:
        """A fresh one-time desk code, replacing any earlier one; good for 15 minutes."""
        code = "-".join(
            "".join(secrets.choice(DESK_CODE_ALPHABET) for _ in range(4)) for _ in range(3)
        )
        self._db.execute("DELETE FROM desk_codes")
        self._db.execute(
            "INSERT INTO desk_codes VALUES (?, ?)",
            (token_hash(code), self._clock() + DESK_CODE_SECONDS),
        )
        return code

    def _consume_desk_code(self, code: str | None) -> None:
        if not code:
            raise StepUpError("The first passkey needs the one-time code from the desk.")
        normalized = code.strip().upper()
        row = self._db.execute(
            "DELETE FROM desk_codes WHERE code_hash = ? RETURNING expires_at",
            (token_hash(normalized),),
        ).fetchone()
        if row is None or row["expires_at"] < self._clock():
            raise StepUpError("That desk code is wrong, used or expired. Print a new one.")

    def reset(self) -> None:
        """Forget every passkey and the authenticator (desk only, spec 7.4)."""
        for table in ("passkeys", "proofs", "challenges", "release_challenges", "desk_codes"):
            self._db.execute(f"DELETE FROM {table}")
        self.totp.clear()
