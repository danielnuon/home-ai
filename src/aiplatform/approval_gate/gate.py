"""The gate itself: approvals, step-ups, settings and controls behind one lock, all audited.

Each public method is one request the gate answers. `server.py` decides which macOS account may
call which method; this module decides what proof each call needs (spec 7.4, 11.7) and records
every request and decision in the audit log (spec 11.4).
"""

import json
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

from aiplatform import control_records
from aiplatform.approval_gate import outbound
from aiplatform.approval_gate.approvals import ApprovalDesk, ApprovalError, requirement
from aiplatform.approval_gate.settings import (
    ChangeRequest,
    HardLimits,
    SettingError,
    SettingSpec,
    SettingsStore,
)
from aiplatform.approval_gate.step_up import StepUpDesk, StepUpError
from aiplatform.approval_gate.totp import SECRET_NAME
from aiplatform.approval_gate.webauthn import RelyingParty
from aiplatform.audit_logger.client import AuditSink
from aiplatform.release.descriptor import DescriptorError, new_descriptor

Channel = Literal["control_center", "discord", "cli"]
SIGNING_KEY_NAME = "gate.signing_key"
RELEASE_FOLDER = "release"
"""Under the control directory: the config applier's inbox, which the watchdog never reads."""


class GateError(Exception):
    """A refusal. `code` is stable for callers; the message is safe to show the Owner."""

    def __init__(self, code: str, message: str) -> None:
        """Keep the code with the message."""
        super().__init__(message)
        self.code = code


class SecretSource(Protocol):
    """Reads the gate's own secrets (through the secrets broker in production)."""

    def get(self, name: str) -> str | None:
        """The secret's value, or None."""
        ...


@dataclass(frozen=True)
class Ask:
    """Who is asking, through which front end, with what proof.

    `proof` is a passkey proof from Brain, or an authenticator code from Discord. Desk requests
    (`cli`) come only from root, which `server.py` checks, and need no further proof.
    """

    channel: Channel
    actor: str
    proof: str | None = None


@dataclass
class GateParts:
    """What the gate is built from."""

    db: sqlite3.Connection
    rp: RelyingParty
    specs: dict[str, SettingSpec]
    secrets: SecretSource
    audit: AuditSink
    control_dir: Path
    clock: Callable[[], float]
    limits: HardLimits = field(default_factory=HardLimits)


class Gate:
    """The approval gate (spec C8). Thread-safe: every request runs under one lock."""

    def __init__(self, parts: GateParts) -> None:
        """Build the desks over one database."""
        self._parts = parts
        self._db = parts.db
        self._lock = threading.RLock()
        self.step_up = StepUpDesk(parts.db, parts.rp, parts.clock)
        self.approvals = ApprovalDesk(parts.db, parts.clock)
        self.settings = SettingsStore(parts.db, parts.specs, parts.limits, parts.clock)
        self.allowlist = outbound.Allowlist(parts.db, parts.clock)

    # Plumbing -----------------------------------------------------------------------------

    def audit(self, event: str, ask: Ask | None, target: str, result: str, **detail: Any) -> None:
        """Write one gate event to the audit log (spec 11.4); never a secret or proof."""
        self._parts.audit.emit(
            {
                "event": event,
                "component": "approval-gate",
                "actor": {"account": ask.actor, "via": ask.channel} if ask else {},
                "target": target,
                "result": result,
                "detail": detail,
            }
        )

    def _prove(self, ask: Ask, needed: bool) -> str:
        """Consume the proof `ask` carries when one is needed; return its kind.

        Args:
            ask: Who asks, through which front end, with what proof.
            needed: Whether this request needs a proof at all.

        Returns:
            The kind of proof used: none, passkey, totp or desk.

        Raises:
            GateError: A proof was needed and is missing or invalid.
        """
        if not needed:
            return "none"
        if ask.channel == "cli":
            return "desk"
        try:
            if ask.channel == "control_center":
                return self.step_up.consume_proof(ask.proof, ["passkey"])
            return self._check_totp(ask.proof or "")
        except StepUpError as error:
            raise GateError("step_up_required", str(error)) from None

    def _check_totp(self, code: str) -> str:
        secret = self._parts.secrets.get(SECRET_NAME)
        if secret is None:
            raise StepUpError("The authenticator is not enrolled. Enroll it at the desk.")
        result = self.step_up.totp.check(secret, code, self._parts.clock())
        if result.locked_now:
            self.audit("alert", None, "totp", "locked", reason="five wrong codes in 15 minutes")
        if not result.ok:
            raise StepUpError(f"The code was refused ({result.reason}).")
        return "totp"

    # State --------------------------------------------------------------------------------

    def kill_switch(self) -> dict[str, Any]:
        """`{"all": bool, "workspaces": [...]}`: what is stopped right now."""
        with self._lock:
            row = self._db.execute(
                "SELECT value_json FROM controls WHERE key = 'kill_switch'"
            ).fetchone()
            value: dict[str, Any] = (
                json.loads(row["value_json"]) if row else {"all": False, "workspaces": []}
            )
            return value

    def is_stopped(self, workspace: str | None) -> bool:
        """Whether tool calls in `workspace` (or anywhere, for None) are stopped."""
        switch = self.kill_switch()
        return bool(switch["all"]) or (workspace is not None and workspace in switch["workspaces"])

    def state(self) -> dict[str, Any]:
        """What Brain shows about the gate: kill switch, passkeys and authenticator."""
        with self._lock:
            return {
                "kill_switch": self.kill_switch(),
                "passkeys": [vars(p) for p in self.step_up.passkeys()],
                "totp_enrolled": self.step_up.totp.enrolled() is not None,
                "pending_approvals": len(self.approvals.pending()),
            }

    # Step-ups and passkeys ----------------------------------------------------------------

    def step_up_options(self) -> dict[str, Any]:
        """Request options for a passkey step-up.

        Returns:
            The WebAuthn request options with a fresh challenge.

        Raises:
            GateError: No passkey yet.
        """
        with self._lock:
            try:
                return self.step_up.step_up_options()
            except StepUpError as error:
                raise GateError("no_passkey", str(error)) from None

    def verify_passkey(self, credential_id: str, response: dict[str, Any]) -> dict[str, Any]:
        """Check an assertion and issue a passkey proof.

        Args:
            credential_id: The passkey's credential id.
            response: The browser's WebAuthn `response` object.

        Returns:
            The proof and its expiry.

        Raises:
            GateError: Refused.
        """
        with self._lock:
            try:
                proof, expires_at = self.step_up.verify_passkey(credential_id, response)
            except StepUpError as error:
                self.audit("step_up", None, credential_id, "refused", reason=str(error))
                raise GateError("step_up_refused", str(error)) from None
            self.audit("step_up", None, credential_id, "ok")
            return {"proof": proof, "expires_at": expires_at}

    def registration_options(self) -> dict[str, Any]:
        """Creation options for a new passkey, and whether the desk code is needed."""
        with self._lock:
            options = self.step_up.registration_options()
            return {"public_key": options, "needs_desk_code": not self.step_up.passkeys()}

    def register_passkey(
        self, response: dict[str, Any], label: str, ask: Ask, desk_code: str | None = None
    ) -> dict[str, Any]:
        """Register a passkey: the first with the desk code, later ones with a step-up.

        Args:
            response: The browser's WebAuthn `response` object.
            label: The Owner's name for the device.
            ask: Who asks, through which front end, with what proof.
            desk_code: The one-time desk code, for the first passkey only.

        Returns:
            The new passkey.

        Raises:
            GateError: Refused.
        """
        with self._lock:
            try:
                info = self.step_up.register(
                    response,
                    label,
                    desk_code=desk_code,
                    proof=ask.proof if ask.channel == "control_center" else None,
                )
            except StepUpError as error:
                self.audit("passkey_added", ask, label, "refused", reason=str(error))
                raise GateError("refused", str(error)) from None
            self.audit("passkey_added", ask, info.credential_id, "ok", label=info.label)
            return vars(info)

    def remove_passkey(self, credential_id: str, ask: Ask) -> None:
        """Remove a passkey behind a step-up.

        Args:
            credential_id: The passkey's credential id.
            ask: Who asks, through which front end, with what proof.

        Raises:
            GateError: Refused.
        """
        with self._lock:
            self._prove(ask, needed=True)
            if not self._db.execute(
                "DELETE FROM passkeys WHERE credential_id = ?", (credential_id,)
            ).rowcount:
                raise GateError("not_found", "That passkey is not registered.")
            self.audit("passkey_removed", ask, credential_id, "ok")

    def check_proof(self, purpose: str, ask: Ask) -> None:
        """Consume a step-up for a gated action the gate does not run itself yet.

        Brain's other gated actions (connections, voice clones, exports and the like) belong to
        services built in later phases; until then the gate checks and spends their proof here,
        so no front end can skip the passkey (spec 7.4).

        Args:
            purpose: What the step-up is for, for the audit log.
            ask: Who asks, through which front end, with what proof.

        Raises:
            GateError: No valid proof.
        """  # noqa: DOC502 raised by self._prove
        with self._lock:
            proof = self._prove(ask, needed=True)
            self.audit("step_up_used", ask, purpose, "ok", proof=proof)

    def desk_code(self) -> str:
        """A one-time code for the first passkey (desk only)."""
        with self._lock:
            self.audit("desk_code", Ask("cli", "root"), "passkeys", "issued")
            return self.step_up.new_desk_code()

    def reset_step_up(self) -> None:
        """Forget every passkey and the authenticator (desk only)."""
        with self._lock:
            self.step_up.reset()
            self.audit("step_up_reset", Ask("cli", "root"), "passkeys", "ok")

    def enroll_totp(self) -> None:
        """Record that the authenticator secret is enrolled (the desk CLI stored it)."""
        with self._lock:
            self.step_up.totp.enroll(SECRET_NAME)
            self.audit("totp_enrolled", Ask("cli", "root"), "totp", "ok")

    # Approvals ----------------------------------------------------------------------------

    def request_approval(self, action: dict[str, Any], requester: str) -> dict[str, Any]:
        """Record a requester's action and return its card.

        Args:
            action: The structured action.
            requester: The requesting account.

        Returns:
            The card: id, action hash, text and expiry.

        Raises:
            GateError: Stopped, malformed, over the limit, or denied before.
        """
        with self._lock:
            if self.is_stopped(action.get("workspace")):
                raise GateError("stopped", "The platform is stopped; nothing can be requested.")
            action = {**action, "requested_by": requester}
            if action.get("tool") in outbound.OUTBOUND_TOOLS:
                self._check_send(action)
            try:
                card = self.approvals.request(action)
            except ApprovalError as error:
                self.audit("approval_request", None, str(action.get("tool")), error.code)
                if error.code == "task_cancelled":
                    self.audit("alert", None, str(action.get("task_id")), "approval_fatigue")
                raise GateError(error.code, str(error)) from None
            self.audit(
                "approval_request", None, card["id"], "pending", sha256=card["action_sha256"]
            )
            return card

    def decide(self, approval_id: str, approve: bool, ask: Ask) -> dict[str, Any]:
        """Approve or deny with the proof the card needs in this front end (spec 11.7).

        Args:
            approval_id: The approval card.
            approve: True to approve, False to deny.
            ask: Who asks, through which front end, with what proof.

        Returns:
            The new status and, when approved, the single-use token.

        Raises:
            GateError: Not found, not pending, or the proof is missing.
        """
        with self._lock:
            try:
                row = self.approvals.get(approval_id)
                tool = json.loads(row["action_json"]).get("tool")
                needs = requirement(
                    row["class"], row["data_class"], sends=tool in outbound.OUTBOUND_TOOLS
                )
                needed = approve and getattr(needs, ask.channel, "none") != "none"
                proof = self._prove(ask, needed)
                via = {
                    "none": ask.channel,
                    "passkey": "passkey",
                    "totp": "discord_totp",
                    "desk": "cli",
                }[proof]
                token = self.approvals.decide(approval_id, approve, ask.actor, via)
            except ApprovalError as error:
                raise GateError(error.code, str(error)) from None
            self.audit(
                "approval_decision",
                ask,
                approval_id,
                "approved" if approve else "denied",
                proof=proof,
            )
            return {
                "id": approval_id,
                "status": "approved" if approve else "denied",
                "token": token,
            }

    def undo(self, approval_id: str, ask: Ask) -> None:
        """Undo a decision inside its hold.

        Args:
            approval_id: The approval card.
            ask: Who asks, through which front end, with what proof.

        Raises:
            GateError: Too late or nothing to undo.
        """
        with self._lock:
            try:
                self.approvals.undo(approval_id)
            except ApprovalError as error:
                raise GateError(error.code, str(error)) from None
            self.audit("approval_undo", ask, approval_id, "ok")

    def redeem(self, approval_id: str, token: str, action: dict[str, Any], requester: str) -> None:
        """Spend a token on the action about to run.

        Args:
            approval_id: The approval card.
            token: The single-use token from the approval.
            action: The structured action.
            requester: The requesting account.

        Raises:
            GateError: Stopped, or the token or action was refused.
        """
        with self._lock:
            if self.is_stopped(action.get("workspace")):
                raise GateError("stopped", "The platform is stopped.")
            if action.get("tool") in outbound.OUTBOUND_TOOLS:
                self._sending_enabled(str(action["tool"]))
            try:
                self.approvals.redeem(approval_id, token, {**action, "requested_by": requester})
            except ApprovalError as error:
                self.audit("approval_redeem", None, approval_id, error.code)
                raise GateError(error.code, str(error)) from None
            self.audit("approval_redeem", None, approval_id, "used")

    # Send path (Phase 16) -----------------------------------------------------------------

    def _sending_enabled(self, tool: str) -> None:
        """Refuse a send tool whose setting is not ``on``.

        Args:
            tool: One of ``outbound.OUTBOUND_TOOLS``.

        Raises:
            GateError: Sending with this tool is off.
        """
        if self.settings.value(outbound.OUTBOUND_TOOLS[tool]) != "on":
            raise GateError("sending_disabled", f"{tool} is turned off.")

    def _check_send(self, action: dict[str, Any]) -> None:
        """Refuse a send request whose stated tier or class is below the gate's own (11.6).

        Args:
            action: The structured action, with ``tier`` and ``class``.

        Raises:
            GateError: Sending is off, the action is malformed, or it understates its tier.
        """
        tool = str(action["tool"])
        self._sending_enabled(tool)
        args = action.get("args")
        if not isinstance(args, dict):
            raise GateError("bad_send", "A send's args are an object.")
        try:
            found = outbound.recipients(tool, args)
            tier = outbound.classify(
                tool, args, self.allowlist.lookup(found), self.allowlist.flags(found)
            )
        except outbound.OutboundError as error:
            self.audit("approval_request", None, tool, "bad_send", reason=str(error))
            raise GateError("bad_send", str(error)) from None
        if action.get("principal") != args.get("principal"):
            raise GateError("bad_send", "The action and its args name different principals.")
        stated = (action.get("tier"), action.get("class"))
        if tier.tier == "T3" and stated != ("T3", "C"):
            self.audit("approval_request", None, tool, "tier_understated", reasons=tier.reasons)
            raise GateError("wrong_tier", "This send is T3: " + "; ".join(tier.reasons))
        if tier.tier == "T2" and stated not in {("T2", "R"), ("T3", "C")}:
            raise GateError("wrong_tier", "This send is T2 (class R).")

    def allow_contact(
        self, approval_id: str, token: str, action: dict[str, Any], requester: str
    ) -> None:
        """Add an allowlist entry by redeeming its approved ``contacts.allow`` card (11.6).

        Args:
            approval_id: The approved class P card.
            token: Its single-use token.
            action: The card's action: tool ``contacts.allow``, class ``P``, the entry in args.
            requester: The requesting account.

        Raises:
            GateError: The action is not a class P ``contacts.allow``, its entry is invalid,
                or the token or action is refused.
        """
        if action.get("tool") != outbound.ALLOW_TOOL or action.get("class") != "P":
            raise GateError("bad_request", "An allowlist entry needs a class P contacts.allow.")
        try:
            entry = outbound.entry_from_args(action.get("args") or {})
        except outbound.OutboundError as error:
            raise GateError("bad_request", str(error)) from None
        with self._lock:
            try:
                self.approvals.redeem(approval_id, token, {**action, "requested_by": requester})
            except ApprovalError as error:
                self.audit("allowlist_add", None, entry.address, error.code)
                raise GateError(error.code, str(error)) from None
            self.allowlist.add(entry, approval_id)
            self.audit("allowlist_add", None, entry.address, "ok", approval=approval_id)

    def remove_contact(self, address: str, ask: Ask) -> bool:
        """Remove an allowlist entry at once; tightening needs no proof.

        Args:
            address: The address.
            ask: Who asks.

        Returns:
            Whether an entry was removed.
        """
        with self._lock:
            removed = self.allowlist.remove(address)
            self.audit("allowlist_remove", ask, address, "ok" if removed else "absent")
            return removed

    def flag_recipient(self, address: str, flag: str, requester: str) -> None:
        """Register a recipient as a tenant or lead, so every message to them is T3.

        Args:
            address: The address.
            flag: ``tenant`` or ``lead``.
            requester: The requesting account.

        Raises:
            GateError: The address or flag is refused.
        """
        with self._lock:
            try:
                self.allowlist.flag(address, flag)
            except outbound.OutboundError as error:
                raise GateError("bad_request", str(error)) from None
            self.audit("recipient_flag", Ask("cli", requester), address, flag)

    # Settings -----------------------------------------------------------------------------

    def change_setting(self, key: str, value: str, ask: Ask) -> dict[str, Any]:
        """Change a setting: one tap to tighten, a step-up to loosen, never past a hard limit.

        Args:
            key: The setting.
            value: The new value.
            ask: Who asks, through which front end, with what proof.

        Returns:
            The new value and which way it moved.

        Raises:
            GateError: Refused, or a loosening change without a valid proof.
        """
        with self._lock:
            try:
                moved = self.settings.plan(key, value)
            except SettingError as error:
                self.audit("setting_change", ask, key, "refused", reason=str(error))
                raise GateError("refused", str(error)) from None
            if moved == "neutral" and value == self.settings.value(key):
                return {"key": key, "value": value, "direction": "neutral"}
            proof = self._prove(ask, needed=moved == "loosen")
            change = self.settings.apply(ChangeRequest(key, value, _via(ask), ask.actor), proof)
            self.audit(
                "setting_change",
                ask,
                key,
                "ok",
                direction=moved,
                proof=proof,
                old=change.old,
                new=change.new,
            )
            return {"key": key, "value": value, "direction": moved, "change_id": change.id}

    def revert_setting(self, key: str, ask: Ask) -> dict[str, Any]:
        """Undo a setting's latest change; reverting a tightening is loosening and needs proof.

        Args:
            key: The setting.
            ask: Who asks, through which front end, with what proof.

        Returns:
            The restored value and which way it moved.

        Raises:
            GateError: Nothing to revert, or no proof where one is needed.
        """
        with self._lock:
            try:
                latest = self.settings.latest_unreverted(key)
                moved = self.settings.plan(key, latest.old)
            except SettingError as error:
                raise GateError("refused", str(error)) from None
            proof = self._prove(ask, needed=moved == "loosen")
            change = self.settings.apply(
                ChangeRequest(key, latest.old, _via(ask), ask.actor), proof, reverts=latest.id
            )
            self.audit("setting_revert", ask, key, "ok", direction=moved, proof=proof)
            return {"key": key, "value": latest.old, "direction": moved, "change_id": change.id}

    # Kill switch and control records ------------------------------------------------------

    def _set_switch(self, switch: dict[str, Any], ask: Ask) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO controls VALUES ('kill_switch', ?, ?, ?)",
            (json.dumps(switch), ask.actor, self._parts.clock()),
        )

    def _log_control(self, action: str, target: str | None, ask: Ask, path: str | None) -> None:
        self._db.execute(
            "INSERT INTO control_requests VALUES (lower(hex(randomblob(8))), ?, ?, ?, ?, 'done', "
            "?, ?)",
            (action, target, ask.channel, ask.channel, path, self._parts.clock()),
        )

    def stop(self, workspace: str | None, ask: Ask) -> dict[str, Any]:
        """Pull the kill switch for everything or one workspace. Never needs a step-up."""
        with self._lock:
            switch = self.kill_switch()
            if workspace is None:
                switch["all"] = True
                # Approved but unspent tokens die with the stop (spec 13.6, "revokes tokens").
                self._db.execute(
                    "UPDATE approvals SET status = 'cancelled', token_hash = NULL "
                    "WHERE status = 'approved'"
                )
            elif workspace not in switch["workspaces"]:
                switch["workspaces"] = sorted([*switch["workspaces"], workspace])
            self._set_switch(switch, ask)
            action = "stop_all" if workspace is None else "stop_workspace"
            self._log_control(action, workspace, ask, None)
            self.audit("kill_switch", ask, workspace or "all", "stopped")
            return switch

    def resume(self, workspace: str | None, ask: Ask) -> dict[str, Any]:
        """Resume after a stop, behind a step-up.

        Args:
            workspace: One workspace, or None for all.
            ask: Who asks, through which front end, with what proof.

        Returns:
            The kill switch as it is now.

        Raises:
            GateError: No valid proof.
        """  # noqa: DOC502 raised by self._prove
        with self._lock:
            proof = self._prove(ask, needed=True)
            switch = self.kill_switch()
            if workspace is None:
                switch = {"all": False, "workspaces": []}
            else:
                switch["workspaces"] = [w for w in switch["workspaces"] if w != workspace]
            self._set_switch(switch, ask)
            self._log_control("resume", workspace, ask, None)
            self.audit("kill_switch", ask, workspace or "all", "resumed", proof=proof)
            return switch

    def control(self, action: str, target: str, ask: Ask) -> str:
        """Sign a control record (restart a service, end image mode) behind a step-up.

        Returns:
            The record's path.

        Args:
            action: The structured action.
            target: What it acts on, such as a service name.
            ask: Who asks, through which front end, with what proof.

        Raises:
            GateError: No valid proof, not a signed action, or no signing key.
        """
        with self._lock:
            if action not in control_records.ACTIONS:
                raise GateError("refused", f"{action} is not a control the gate signs.")
            self._prove(ask, needed=True)
            key = self._parts.secrets.get(SIGNING_KEY_NAME)
            if key is None:
                raise GateError("unavailable", "The gate's signing key is not installed.")
            signed = control_records.sign_record(key, action, target, self._parts.clock())
            path = control_records.write_record(self._parts.control_dir, signed)
            self._log_control(action, target, ask, str(path))
            self.audit(
                "control_record",
                ask,
                target,
                "signed",
                action=action,
                record=signed["record"]["id"],
            )
            return str(path)

    # Platform releases (C18; decision 225) ------------------------------------------------

    def release_options(self, commit: str, from_commit: str) -> dict[str, Any]:
        """Passkey request options that approve installing exactly `commit` over `from_commit`.

        Args:
            commit: The full commit id to install.
            from_commit: The installed commit's full id, or "".

        Returns:
            The WebAuthn options and the descriptor the challenge is the hash of.

        Raises:
            GateError: A malformed commit id, or no passkey yet.
        """
        with self._lock:
            try:
                descriptor = new_descriptor(commit, from_commit, self._parts.clock())
                options = self.step_up.release_options(descriptor)
            except DescriptorError as error:
                raise GateError("bad_request", str(error)) from None
            except StepUpError as error:
                raise GateError("no_passkey", str(error)) from None
            return {"public_key": options, "descriptor": descriptor.to_json()}

    def approve_release(self, credential_id: str, response: dict[str, Any]) -> dict[str, Any]:
        """Check the Owner's passkey over a release and sign the applier's install record.

        The record carries the descriptor and the assertion, so the applier can check the
        passkey itself against keys pinned at the desk instead of trusting this signature.

        Args:
            credential_id: The passkey the browser used.
            response: The browser's WebAuthn `response` object.

        Returns:
            The record id and the approved commit.

        Raises:
            GateError: The passkey was refused, or the signing key is missing.
        """
        with self._lock:
            ask = Ask("control_center", "owner")
            try:
                descriptor = self.step_up.verify_release(credential_id, response)
            except StepUpError as error:
                self.audit("release_approval", ask, credential_id, "refused", reason=str(error))
                raise GateError("step_up_refused", str(error)) from None
            key = self._parts.secrets.get(SIGNING_KEY_NAME)
            if key is None:
                raise GateError("unavailable", "The gate's signing key is not installed.")
            assertion = {
                name: response[name]
                for name in ("clientDataJSON", "authenticatorData", "signature")
                if isinstance(response.get(name), str)
            }
            signed = control_records.sign_record(
                key,
                "install_release",
                descriptor.commit,
                self._parts.clock(),
                {
                    "descriptor": descriptor.to_json(),
                    "credential_id": credential_id,
                    "assertion": assertion,
                },
            )
            inbox = self._parts.control_dir / RELEASE_FOLDER
            inbox.mkdir(parents=True, exist_ok=True)
            control_records.write_record(inbox, signed)
            # Not in `control_requests`: its CHECK lists the watchdog's actions, and an installed
            # gate.db keeps that table; the audit log is the record of every install approval.
            self.audit(
                "control_record",
                ask,
                descriptor.commit,
                "signed",
                action="install_release",
                record=signed["record"]["id"],
                proof="passkey",
            )
            return {"record": signed["record"]["id"], "commit": descriptor.commit}


def _via(ask: Ask) -> Literal["discord", "control_center", "desk"]:
    return "desk" if ask.channel == "cli" else ask.channel
