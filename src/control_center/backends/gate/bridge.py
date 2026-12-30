"""The approval gate as Brain sees it once the real gate runs (Phase 4, spec 24.1).

Phase 4's functions go to the real gate over its socket: the passkey step-up (WebAuthn, checked
by the gate), registering and removing passkeys (the first with the desk code), the settings
store with its history, the kill switch, and signed restarts. Every other gated action in Brain
still spends a real passkey proof at the gate (`check_proof`), so no page can skip the step-up.

Approval cards come from the gate too (decision 247): the gate's pending cards, a batch folded
into one card (`cards.py`), listed before any mock-world card. Brain keeps only what the gate
does not: the messages the Owner unticked in each batch, and each card it decided in the last
few minutes, so the card can show its result and be undone. Brain never receives a token.

What later phases own (contacts, connections, voice, records) still comes from the mock world,
which this class extends, so every Brain page keeps working while the services behind it are
built. The mock world is also where the gate's answers are mirrored for display, so the pages
read one model.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from aiplatform.approval_gate.client import GateClient, GateRefusedError
from control_center.backends.errors import (
    ConflictError,
    NotFoundError,
    RefusedError,
    StepUpRequiredError,
)
from control_center.backends.gate import cards
from control_center.backends.local_queue import EXPORT_PATH
from control_center.backends.mock.fixtures import platform as platform_fixtures
from control_center.backends.mock.gate import APPROVAL_PAGES, UNDO_WINDOW, MockApprovalGate
from control_center.backends.mock.world import MockWorld
from control_center.backends.queue_alerts import STORE, QueueAlerts
from control_center.contract.accounts import (
    NewPasskey,
    Passkey,
    PasskeyOptions,
    RecoveryCodes,
    SecurityResult,
    TotpReset,
    Workspace,
)
from control_center.contract.gate import (
    Approval,
    ApprovalDecision,
    BatchToggle,
    DraftEdit,
    PlatformState,
    Setting,
    SettingChange,
    SettingsIndex,
    StepUpChallenge,
    StepUpProof,
)
from control_center.contract.today import Alert, AlertAction

DECIDED_KEPT = 50
"""How many cards Brain decided it keeps showing (newest first), with their result."""

DESK_ONLY = (
    "With the real gate this is done at the desk: sudo aigate totp-enroll for the authenticator."
)


def _when(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, UTC)


class GateBridge(MockApprovalGate):
    """`ApprovalGate` backed by the real gate for Phase 4's functions."""

    def __init__(
        self,
        world: MockWorld,
        client: GateClient,
        *,
        alerts: QueueAlerts | None = None,
        queue_export: Path = EXPORT_PATH,
    ) -> None:
        """Use `client` for the gate and `world` for everything later phases own.

        `alerts` are Today's; by default the ones in the local queue's export.
        """
        super().__init__(world)
        self._alerts = alerts or QueueAlerts(queue_export, STORE, world.clock)
        self._client = client
        self._spent: set[str] = set()
        """Proofs the gate already spent on this request, so the mock's display step skips them."""
        self._excluded: dict[str, set[str]] = {}
        """The messages the Owner unticked, by batch id; the gate decides only at approval."""
        self._decided: dict[str, tuple[Approval, list[str]]] = {}
        """Cards decided here, newest last, with the gate approval ids each covers."""
        # The Security page lists the world's passkeys; start from the gate's, not the mock seed,
        # so a gate with none shows none and the first one asks for the desk code.
        try:
            self._sync_passkeys()
        except (RefusedError, ConflictError, StepUpRequiredError, NotFoundError, OSError):
            self._world.accounts.passkeys = {}

    # Today's alerts -----------------------------------------------------------------------

    def alerts(self) -> list[Alert]:
        """What the local queue says needs the Owner and they have not put aside."""
        if not self._world.live:
            return super().alerts()
        return self._alerts.alerts()

    def alert_action(self, alert_id: str, action: AlertAction) -> Alert:
        """Acknowledge, snooze or reopen one of them, then refresh open Today pages."""
        if not self._world.live:
            return super().alert_action(alert_id, action)
        changed = self._alerts.act(alert_id, action)
        self._world.bus.changed("today")
        return changed

    # Plumbing -----------------------------------------------------------------------------

    def _call(self, op: str, *, why: str | None = None, **fields: Any) -> Any:
        """Ask the gate; turn a refusal into the error Brain's routes answer with.

        Args:
            op: The gate operation.
            why: What to tell the Owner if a step-up is needed.
            **fields: Its fields.

        Returns:
            The gate's result.

        Raises:
            StepUpRequiredError: The gate wants a (fresh) passkey; `why` says why to the Owner.
            NotFoundError: The gate does not know the thing named.
            RefusedError: Past a limit, invalid, or the gate is unreachable.
            ConflictError: Any other refusal, such as a card already decided.
        """
        try:
            return self._client.call(op, **fields)
        except GateRefusedError as error:
            if error.code in ("step_up_required", "step_up_refused"):
                raise StepUpRequiredError(why or str(error)) from None
            if error.code == "not_found":
                raise NotFoundError(str(error)) from None
            if error.code in ("refused", "unreachable", "unavailable", "no_passkey"):
                raise RefusedError(str(error)) from None
            raise ConflictError(str(error)) from None

    def _require_step_up(self, step_up: str | None, why: str) -> None:
        """Spend the proof at the gate, unless the gate already spent it on this request."""
        if step_up and step_up in self._spent:
            self._spent.discard(step_up)
            return
        self._call("check_proof", why=why, purpose=why, proof=step_up)

    # Approval cards (decision 247) --------------------------------------------------------

    def _gate_cards(self) -> list[Approval]:
        """The gate's pending cards, each batch folded into one."""
        rows = self._call("pending")
        pending = cards.cards(rows, self._excluded, self._world.clock())
        live = {c.id for c in pending}
        self._excluded = {k: v for k, v in self._excluded.items() if k in live}
        return pending

    def _gate_card(self, approval_id: str) -> Approval | None:
        """One pending gate card, or None when the gate has no pending card with this id."""
        return next((c for c in self._gate_cards() if c.id == approval_id), None)

    def _owned(self, approval_id: str) -> bool:
        """Whether a card id is the gate's (an approval or a batch), not the mock world's."""
        return approval_id.startswith(("ap_", "bt_"))

    def list_approvals(self) -> list[Approval]:
        """The gate's pending cards, then the cards decided here, then the mock world's."""
        decided = [card for card, _ in reversed(self._decided.values())]
        return [*self._gate_cards(), *decided, *super().list_approvals()]

    def decide(self, approval_id: str, decision: ApprovalDecision, step_up: str | None) -> Approval:
        """Approve or deny a gate card at the gate, which checks the proof the card needs.

        A batch approves its ticked messages and denies the rest with one decision. The deny
        reason is not passed on yet: the gate has no field for it.

        Args:
            approval_id: The card (``ap_`` an approval, ``bt_`` a batch).
            decision: The Owner's answer.
            step_up: A passkey proof, needed when the card asks for one.

        Returns:
            The card in its new state, with an undo window.

        Raises:
            ConflictError: The card was already decided or has expired.
        """  # noqa: DOC503 the gate's other refusals are raised by self._call
        if not self._owned(approval_id):
            return super().decide(approval_id, decision, step_up)
        card = self._gate_card(approval_id)
        if card is None:
            raise ConflictError("This card was already decided, or it expired. Nothing was sent.")
        approve = decision.decision == "approve"
        why = "This approval needs your passkey."
        if card.batch is not None:
            ticked = [m.id for m in card.batch if m.included] if approve else []
            self._call("decide_batch", why=why, id=approval_id, approve=ticked, proof=step_up)
            items = [m.id for m in card.batch]
            sent = f" {len(ticked)} of {len(items)}" if approve and len(ticked) < len(items) else ""
        else:
            self._call("decide", why=why, id=approval_id, approve=approve, proof=step_up)
            items, sent = [approval_id], ""
        note = f"Approved · sending{sent}" if approve else f"Denied · {card.employee_name} notified"
        done = card.model_copy(
            update={
                "state": "approved" if approve else "denied",
                "decided_note": note,
                "undo_until": self._world.clock() + UNDO_WINDOW,
            }
        )
        self._decided[approval_id] = (done, items)
        while len(self._decided) > DECIDED_KEPT:
            del self._decided[next(iter(self._decided))]
        self._excluded.pop(approval_id, None)
        self._world.bus.changed(*APPROVAL_PAGES)
        return done

    def undo_decision(self, approval_id: str) -> Approval:
        """Undo a gate decision inside its hold; the gate refuses once the hold has passed.

        Args:
            approval_id: The card.

        Returns:
            The card, pending again.

        Raises:
            ConflictError: Nothing decided here to undo, or too late.
        """  # noqa: DOC503 the gate's refusal is raised by self._call
        if not self._owned(approval_id):
            return super().undo_decision(approval_id)
        if approval_id not in self._decided:
            raise ConflictError("There is nothing to undo on this card.")
        card, items = self._decided[approval_id]
        for item in items:
            self._call("undo", id=item)
        del self._decided[approval_id]
        self._world.bus.changed(*APPROVAL_PAGES)
        again = self._gate_card(approval_id)
        return again or card.model_copy(
            update={"state": "pending", "decided_note": None, "undo_until": None}
        )

    def toggle_batch_message(
        self, approval_id: str, message_id: str, toggle: BatchToggle
    ) -> Approval:
        """Tick or untick one message of a gate batch; the gate hears of it only at approval.

        Args:
            approval_id: The batch card.
            message_id: One of its messages.
            toggle: Whether to send it.

        Returns:
            The card with its batch as it is now.

        Raises:
            ConflictError: The card is no longer pending, or nothing would be left to send.
            NotFoundError: No such message on the card.
        """
        if not self._owned(approval_id):
            return super().toggle_batch_message(approval_id, message_id, toggle)
        card = self._gate_card(approval_id)
        if card is None or card.batch is None:
            raise ConflictError("This card was already decided.")
        if message_id not in {m.id for m in card.batch}:
            raise NotFoundError("That message isn't on this card.")
        excluded = set(self._excluded.get(approval_id, set()))
        if toggle.included:
            excluded.discard(message_id)
        else:
            excluded.add(message_id)
        if len(excluded) >= len(card.batch):
            raise ConflictError("Keep at least one message, or deny the card.")
        self._excluded[approval_id] = excluded
        self._world.bus.changed(*APPROVAL_PAGES)
        updated = self._gate_card(approval_id)
        if updated is None:
            raise ConflictError("This card was already decided.")
        return updated

    def edit_draft(self, approval_id: str, edit: DraftEdit) -> Approval:
        """A gate card's message is fixed by the hash its approval names, so it can't be edited.

        Args:
            approval_id: The card.
            edit: The new wording.

        Returns:
            The mock world's card, for a card that is not the gate's.

        Raises:
            ConflictError: The card is the gate's.
        """
        if self._owned(approval_id):
            raise ConflictError(
                "This message can't be reworded here. Deny it and ask for a new draft."
            )
        return super().edit_draft(approval_id, edit)

    def allow_recipient(self, approval_id: str, step_up: str | None) -> Approval:
        """Allowlisting from a gate card is not wired yet; the mock world's cards still can.

        Args:
            approval_id: The card.
            step_up: A passkey proof.

        Returns:
            The mock world's card, for a card that is not the gate's.

        Raises:
            ConflictError: The card is the gate's.
        """
        if self._owned(approval_id):
            raise ConflictError("Allowing a contact from this card isn't built yet.")
        return super().allow_recipient(approval_id, step_up)

    # Step-up and passkeys -----------------------------------------------------------------

    def create_step_up_challenge(self) -> StepUpChallenge:
        """WebAuthn request options from the gate."""
        options = self._call("step_up_options")
        return StepUpChallenge(challenge=options["challenge"], public_key=options)

    def verify_step_up(self, challenge: str, assertion: str) -> StepUpProof:
        """Pass the browser's assertion to the gate, which checks it and issues the proof.

        Args:
            challenge: The challenge the browser signed (the gate reads it from the assertion).
            assertion: `{"id", "response"}` from `navigator.credentials.get`, as JSON.

        Returns:
            The gate's single-use proof.

        Raises:
            StepUpRequiredError: The assertion is malformed or the gate refused it.
        """  # noqa: DOC503 the gate's refusal is raised by self._call
        del challenge
        try:
            credential = json.loads(assertion)
            credential_id, response = credential["id"], credential["response"]
        except (ValueError, KeyError, TypeError):
            raise StepUpRequiredError("The passkey answer was unreadable. Try again.") from None
        result = self._call("verify_passkey", credential_id=credential_id, response=response)
        return StepUpProof(proof=result["proof"], expires_at=_when(result["expires_at"]))

    def _sync_passkeys(self) -> None:
        state = self._call("state")
        self._world.accounts.passkeys = {
            p["credential_id"]: Passkey(
                id=p["credential_id"],
                name=p["label"],
                meta=f"Added {_when(p['created']):%b %-d}"
                + (f" · last used {_when(p['last_used']):%b %-d}" if p["last_used"] else ""),
            )
            for p in state["passkeys"]
        }

    def passkey_options(self) -> PasskeyOptions:
        """WebAuthn creation options, and whether this is the first passkey."""
        result = self._call("registration_options")
        self._sync_passkeys()
        return PasskeyOptions(
            public_key=result["public_key"], needs_desk_code=result["needs_desk_code"]
        )

    def add_passkey(self, new: NewPasskey, step_up: str | None) -> Passkey:
        """Register a passkey at the gate: the first with the desk code, later ones with a step-up.

        Args:
            new: The passkey to register.
            step_up: A proof from `verify_step_up`.

        Returns:
            The new passkey.

        Raises:
            RefusedError: No credential came from the browser.
        """
        try:
            response = json.loads(new.credential or "")["response"]
        except (ValueError, KeyError, TypeError):
            raise RefusedError("The browser didn't return a passkey. Try again.") from None
        info = self._call(
            "register_passkey",
            why="Adding a passkey needs one you already have.",
            response=response,
            label=new.name,
            desk_code=new.desk_code,
            proof=step_up,
        )
        self._sync_passkeys()
        self._world.bus.changed("security", "setup")
        return self._world.accounts.passkeys[info["credential_id"]]

    def remove_passkey(self, passkey_id: str, step_up: str | None) -> SecurityResult:
        """Remove a passkey at the gate, behind a step-up."""
        self._call(
            "remove_passkey",
            why="Removing a passkey needs your passkey.",
            credential_id=passkey_id,
            proof=step_up,
        )
        self._sync_passkeys()
        self._world.bus.changed("security")
        return SecurityResult(message="The passkey is removed")

    def reset_totp(self, step_up: str | None) -> TotpReset:
        """The authenticator secret is enrolled at the desk with the real gate.

        Args:
            step_up: A proof from `verify_step_up`.

        Returns:
            Never returns.

        Raises:
            RefusedError: Always, with where to do it.
        """
        del step_up
        raise RefusedError(DESK_ONLY)

    def regenerate_recovery_codes(self, step_up: str | None) -> RecoveryCodes:
        """Recovery codes are not built yet; losing both factors is recovered at the desk.

        Args:
            step_up: A proof from `verify_step_up`.

        Returns:
            Never returns.

        Raises:
            RefusedError: Always, with the desk recovery path.
        """
        del step_up
        raise RefusedError(
            "Recovery codes arrive later. If both factors are lost, run sudo aigate "
            "step-up-reset at the desk."
        )

    # Settings -----------------------------------------------------------------------------

    def _mirror(self, setting: Setting, value: str) -> None:
        if value == setting.value:
            return
        setting.history.insert(
            0, SettingChange(at=self._world.clock(), old=setting.value, new=value, via="brain")
        )
        setting.value = value
        self._world.bus.changed("settings", setting.owner_page, "today", "platform")

    def settings(self) -> SettingsIndex:
        """The gate's current values, shown with the labels and history Brain keeps."""
        values: dict[str, str] = self._call("settings")
        for key, value in values.items():
            setting = self._world.settings.get(key)
            if setting is not None:
                setting.value = value
        return super().settings()

    def change_setting(self, key: str, value: str, step_up: str | None) -> Setting:
        """Change a setting at the gate, which applies the tighten-or-loosen rule itself."""
        setting = self._setting(key)
        self._call(
            "change_setting",
            why=f"Changing {setting.label} loosens a safeguard.",
            key=key,
            value=value,
            proof=step_up,
        )
        self._mirror(setting, value)
        return setting

    def revert_setting(self, key: str, step_up: str | None) -> Setting:
        """Revert a setting's latest change at the gate; reverting a tightening loosens."""
        setting = self._setting(key)
        result = self._call(
            "revert_setting",
            why=f"Reverting {setting.label} loosens a safeguard.",
            key=key,
            proof=step_up,
        )
        self._mirror(setting, result["value"])
        return setting

    # Kill switch and controls -------------------------------------------------------------

    def platform_state(self) -> PlatformState:
        """Brain's banners, with the kill switch read from the gate."""
        self._world.stopped = bool(self._call("kill_switch")["all"])
        return super().platform_state()

    def stop_all(self) -> PlatformState:
        """Pull the kill switch at the gate. Never needs a step-up."""
        self._call("stop")
        return super().stop_all()

    def resume_all(self, step_up: str | None) -> PlatformState:
        """Resume at the gate, behind a passkey."""
        self._call("resume", why="Resuming after a stop needs your passkey.", proof=step_up)
        self._world.stopped = False
        self._world.bus.changed("*")
        return super().platform_state()

    def stop_workspace(self, workspace_id: str) -> Workspace:
        """Stop one workspace at the gate. Never needs a step-up."""
        workspace = super().stop_workspace(workspace_id)
        self._call("stop", workspace=workspace_id)
        return workspace

    def resume_workspace(self, workspace_id: str, step_up: str | None) -> Workspace:
        """Resume one workspace at the gate, behind a passkey."""
        self._call(
            "resume",
            why="Resuming a workspace needs your passkey.",
            workspace=workspace_id,
            proof=step_up,
        )
        if step_up:
            self._spent.add(step_up)
        return super().resume_workspace(workspace_id, step_up)

    def restart_service(self, service_id: str, step_up: str | None) -> None:
        """Have the gate sign a restart record for the watchdog, behind a passkey.

        Args:
            service_id: The service to restart.
            step_up: A proof from `verify_step_up`.

        Raises:
            NotFoundError: No such service.
        """
        known = {s.id for group in platform_fixtures.service_groups() for s in group.services}
        if service_id not in known:
            raise NotFoundError("That service doesn't exist.")
        self._call(
            "control",
            why="Restarting a service needs your passkey.",
            action="restart_service",
            target=service_id,
            proof=step_up,
        )
        if step_up:
            self._spent.add(step_up)
        super().restart_service(service_id, step_up)
