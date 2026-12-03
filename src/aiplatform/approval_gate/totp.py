"""Authenticator codes for Discord step-ups (spec 7.4, RFC 6238).

Standard 30-second, 6-digit, HMAC-SHA1 codes, which every free authenticator app reads. The
secret is enrolled at the desk and kept in the System keychain through the secrets broker; the
gate keeps only its name (`totp.secret_ref`), the last step used, and recent failures.

Rules (spec 7.4, 25.1 "Approval"): each code works once, and so does every earlier code; one
step of clock drift either way is accepted; five wrong codes in 15 minutes lock TOTP step-up
for 15 minutes and alert the Owner.
"""

import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import struct
import urllib.parse
from dataclasses import dataclass

STEP_SECONDS = 30
DIGITS = 6
DRIFT_STEPS = 1
MAX_FAILURES = 5
FAILURE_WINDOW = 15 * 60
LOCK_SECONDS = 15 * 60
SECRET_NAME = "gate.totp_secret"
"""The secret's name in the broker; the `gate` namespace is readable only by `aigate`."""


def new_secret() -> str:
    """A fresh 160-bit secret in unpadded base32, as authenticator apps expect."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def provisioning_uri(secret: str, account: str = "Owner", issuer: str = "Home AI") -> str:
    """The `otpauth://` URI an authenticator app scans as a QR code."""
    label = urllib.parse.quote(f"{issuer}:{account}")
    query = urllib.parse.urlencode({"secret": secret, "issuer": issuer, "digits": DIGITS})
    return f"otpauth://totp/{label}?{query}"


def code_at(secret: str, step: int) -> str:
    """The code for one 30-second step (RFC 4226 dynamic truncation)."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


@dataclass(frozen=True)
class TotpResult:
    """The outcome of one code check."""

    ok: bool
    reason: str = ""
    locked_now: bool = False
    """True when this failure is the one that locked step-up, so the caller alerts the Owner."""


class TotpVerifier:
    """Checks codes against the enrolled secret, keeping its state in `gate.db`'s `totp` row."""

    def __init__(self, db: sqlite3.Connection) -> None:
        """Use `db`; the caller serializes access."""
        self._db = db

    def enroll(self, secret_ref: str = SECRET_NAME) -> None:
        """Record that a secret is enrolled under `secret_ref`, clearing any old state."""
        self._db.execute(
            "INSERT OR REPLACE INTO totp (id, secret_ref, last_used_step, failures_json, "
            "locked_until) VALUES (1, ?, -1, '[]', 0)",
            (secret_ref,),
        )

    def enrolled(self) -> str | None:
        """The secret's broker name, or None before enrollment."""
        row = self._db.execute("SELECT secret_ref FROM totp WHERE id = 1").fetchone()
        return None if row is None else str(row["secret_ref"])

    def clear(self) -> None:
        """Forget the enrollment (desk reset)."""
        self._db.execute("DELETE FROM totp")

    def check(self, secret: str, code: str, now: float) -> TotpResult:
        """Check one code at time `now`, consuming it on success.

        Args:
            secret: The enrolled secret, read from the broker by the caller.
            code: What the Owner typed.
            now: Seconds since the epoch.

        Returns:
            Whether the code was accepted, and why not.
        """
        row = self._db.execute("SELECT * FROM totp WHERE id = 1").fetchone()
        if row is None:
            return TotpResult(ok=False, reason="not_enrolled")
        if now < row["locked_until"]:
            return TotpResult(ok=False, reason="locked")
        step = self._matching_step(secret, code.strip(), int(now // STEP_SECONDS))
        if step is not None and step > row["last_used_step"]:
            self._db.execute(
                "UPDATE totp SET last_used_step = ?, failures_json = '[]' WHERE id = 1", (step,)
            )
            return TotpResult(ok=True)
        return self._fail(row, now, "reused" if step is not None else "wrong")

    @staticmethod
    def _matching_step(secret: str, code: str, current: int) -> int | None:
        if len(code) != DIGITS or not code.isdigit():
            return None
        for step in range(current - DRIFT_STEPS, current + DRIFT_STEPS + 1):
            if hmac.compare_digest(code_at(secret, step), code):
                return step
        return None

    def _fail(self, row: sqlite3.Row, now: float, reason: str) -> TotpResult:
        failures = [t for t in json.loads(row["failures_json"]) if t > now - FAILURE_WINDOW]
        failures.append(now)
        locked_until = now + LOCK_SECONDS if len(failures) >= MAX_FAILURES else 0.0
        self._db.execute(
            "UPDATE totp SET failures_json = ?, locked_until = ? WHERE id = 1",
            (json.dumps([] if locked_until else failures), locked_until),
        )
        return TotpResult(ok=False, reason=reason, locked_now=bool(locked_until))
