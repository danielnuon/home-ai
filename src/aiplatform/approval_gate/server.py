"""The gate's socket: who may ask what (spec 10.13).

The caller's account comes from the socket's peer user ID, which it cannot forge:

- `aiportal` (Brain) acts for the Owner, whose identity Brain checked (tailnet login, session,
  CSRF). Its asks go through the `control_center` channel, so loosening and class C need a passkey.
- `aitools` (tool server and pipeline engine) may request approvals, collect and redeem tokens,
  and read the kill switch. It can never decide, change a setting or resume.
- `aivault` (the vault service) may request, collect and redeem approvals for `vault.apply` only,
  spend a vault view proof and read the kill switch. It can never decide.
- `root` is the desk CLI (`aigate`, run with `sudo`, which asks for the administrator password):
  the `cli` channel, plus desk codes, the step-up reset and TOTP enrollment.

Any other account, and any op not in its row, is refused and audited.
"""

from collections.abc import Callable
from typing import Any

from aiplatform.approval_gate.approvals import held_until
from aiplatform.approval_gate.gate import Ask, Gate, GateError
from aiplatform.approval_gate.outbound import Entry
from aiplatform.audit_logger.server import user_of_uid
from aiplatform.ipc import Json

PORTAL, TOOLS, ROOT = "aiportal", "aitools", "root"
AIVAULT = "aivault"

OPS: dict[str, frozenset[str]] = {
    "state": frozenset({PORTAL, ROOT}),
    "kill_switch": frozenset({PORTAL, TOOLS, ROOT, AIVAULT}),
    "pending": frozenset({PORTAL, ROOT}),
    "settings": frozenset({PORTAL, ROOT}),
    "setting_history": frozenset({PORTAL, ROOT}),
    "step_up_options": frozenset({PORTAL}),
    "verify_passkey": frozenset({PORTAL}),
    "registration_options": frozenset({PORTAL}),
    "register_passkey": frozenset({PORTAL}),
    "remove_passkey": frozenset({PORTAL, ROOT}),
    "check_proof": frozenset({PORTAL}),
    "redeem_view_proof": frozenset({ROOT, AIVAULT}),
    "decide": frozenset({PORTAL, ROOT}),
    "undo": frozenset({PORTAL, ROOT}),
    "change_setting": frozenset({PORTAL, ROOT}),
    "revert_setting": frozenset({PORTAL, ROOT}),
    "stop": frozenset({PORTAL, TOOLS, ROOT}),
    "resume": frozenset({PORTAL, ROOT}),
    "control": frozenset({PORTAL, ROOT}),
    "release_options": frozenset({PORTAL}),
    "approve_release": frozenset({PORTAL}),
    "request_approval": frozenset({TOOLS, AIVAULT}),
    "redeem": frozenset({TOOLS, AIVAULT}),
    "request_batch": frozenset({TOOLS}),
    "batch": frozenset({PORTAL, ROOT}),
    "decide_batch": frozenset({PORTAL, ROOT}),
    "collect": frozenset({TOOLS, AIVAULT}),
    "allowlist": frozenset({PORTAL, TOOLS, ROOT}),
    "allow_contact": frozenset({TOOLS}),
    "remove_contact": frozenset({PORTAL, ROOT}),
    "flag_recipient": frozenset({PORTAL, TOOLS, ROOT}),
    "desk_code": frozenset({ROOT}),
    "reset_step_up": frozenset({ROOT}),
    "enroll_totp": frozenset({ROOT}),
}
"""Each op and the accounts that may call it. `aitools` may stop (an S1 incident, spec 17.9).

Agents read the allowlist and flag tenants or leads (flagging only adds friction), but add a
contact only by redeeming an Owner-approved ``contacts.allow`` card; removing one is the
Owner's (11.6). Batch cards are requested by `aitools` and decided by the Owner (decision 246).
Only the scheduler daemon (root) redeems a passkey proof that Brain forwards for a restricted
view or a statement import, so a compromised Brain can't do either without the Owner's passkey
(decisions 252, 255).
"""

VIEW_PURPOSES = frozenset(
    {"restricted_view:finance", "restricted_view:vault", "restricted_write:finance_import"}
)
"""What a forwarded proof may be spent on: the Finance view, the vault view,
and each statement import (255)."""

VAULT_TOOL = "vault.apply"
"""Atlas's approved changes to notes: only the vault service may request or redeem it (spec v2
15.3)."""


def _ask(account: str, request: Json) -> Ask:
    if account == ROOT:
        return Ask("cli", "root")
    return Ask("control_center", "owner", request.get("proof"))


def _redeem_view_proof(gate: Gate, request: Json, account: str) -> None:
    """Spend the Owner's passkey proof that Brain forwarded for a restricted view.

    The ask is built as Brain's, never as the desk's, so root's own channel can't stand in for
    the passkey.

    Args:
        gate: The gate.
        request: ``purpose`` (one of `VIEW_PURPOSES`) and ``proof``.
        account: The caller's account.

    Raises:
        GateError: The purpose is unknown, or the proof is missing or invalid.
    """  # noqa: DOC502 check_proof raises the proof errors
    purpose = _str(request, "purpose")
    if purpose not in VIEW_PURPOSES:
        raise GateError("bad_request", "That view doesn't take a passkey proof.")
    if account == AIVAULT and purpose != "restricted_view:vault":
        raise GateError("denied", "The vault service may spend only vault view proofs.")
    gate.check_proof(purpose, Ask("control_center", "owner", _str(request, "proof")))


def _check_tool(gate: Gate, account: str, action: dict[str, Any]) -> None:
    """Keep `VAULT_TOOL` and the vault service to each other; a refused account is audited.

    Args:
        gate: The gate.
        account: The caller's account.
        action: The structured action.

    Raises:
        GateError: The tool isn't text, another account asks for `VAULT_TOOL`, the vault service
            asks for another tool, or a vault change isn't class R on public or internal notes.
    """
    tool = _str(action, "tool")
    vault_change = tool == VAULT_TOOL
    if (account == AIVAULT) != vault_change:
        gate.audit("gate_request", Ask("control_center", account), tool[:64], "denied")
        raise GateError("denied", "That account may not use this tool.")
    if vault_change and (
        action.get("class") != "R" or action.get("data_class") not in ("public", "internal")
    ):
        raise GateError("bad_request", "A vault change is class R and public or internal.")


def _request_approval(gate: Gate, request: Json, account: str) -> dict[str, Any]:
    action = _dict(request, "action")
    _check_tool(gate, account, action)
    return gate.request_approval(action, account, hold=account != AIVAULT)


def _redeem(gate: Gate, request: Json, account: str) -> None:
    action = _dict(request, "action")
    _check_tool(gate, account, action)
    gate.redeem(_str(request, "id"), _str(request, "token"), action, account)


def _request_batch(gate: Gate, request: Json, account: str) -> dict[str, Any]:
    actions = _list(request, "actions")
    for action in actions:
        if isinstance(action, dict):  # the gate refuses anything else
            _check_tool(gate, account, action)
    return gate.request_batch(actions, account)


def _str(request: Json, name: str) -> str:
    value = request.get(name)
    if not isinstance(value, str):
        raise GateError("bad_request", f"{name} must be a string")
    return value


def _dict(request: Json, name: str) -> dict[str, Any]:
    value = request.get(name)
    if not isinstance(value, dict):
        raise GateError("bad_request", f"{name} must be an object")
    return value


def _list(request: Json, name: str) -> list[Any]:
    value = request.get(name)
    if not isinstance(value, list):
        raise GateError("bad_request", f"{name} must be a list")
    return value


def _pending(gate: Gate) -> list[dict[str, Any]]:
    """Pending cards with ``held_until`` (quiet hours, 11.8) and ``batch_id`` for the front ends.

    ``token_hash`` is left out: a front end never needs it.
    """
    batches = gate.batch_ids()
    return [
        {
            **{key: row[key] for key in row.keys() if key != "token_hash"},  # noqa: SIM118 a Row iterates values
            "held_until": held_until(row),
            "batch_id": batches.get(row["id"]),
        }
        for row in gate.approvals.pending()
    ]


def _without_token(result: dict[str, Any]) -> dict[str, Any]:
    """A decision as the deciding front end sees it: the requester collects the token itself."""
    return {key: value for key, value in result.items() if key != "token"}


def _without_tokens(result: dict[str, Any]) -> dict[str, Any]:
    """A batch decision with the approved ids only (decision 247)."""
    return {**result, "approved": sorted(result["approved"])}


def _entry(entry: Entry) -> dict[str, Any]:
    return {
        "address": entry.address,
        "name": entry.name,
        "domain": entry.domain,
        "principal": entry.principal,
        "kinds": sorted(entry.kinds),
    }


def _optional(request: Json, name: str) -> str | None:
    value = request.get(name)
    return value if isinstance(value, str) else None


class GateServer:
    """Answers one request line for the account behind it."""

    def __init__(self, gate: Gate, user_of: Callable[[int], str] = user_of_uid) -> None:
        """Serve `gate`; `user_of` maps a peer user ID to an account name."""
        self.gate = gate
        self._user_of = user_of

    def handle(self, uid: int, request: Json) -> Json:
        """Answer `request` from the process running as `uid`."""
        op = request.get("op")
        account = self._user_of(uid)
        if not isinstance(op, str) or account not in OPS.get(op, frozenset()):
            self.gate.audit("gate_request", Ask("control_center", account), str(op), "denied")
            return {"ok": False, "error": "denied"}
        try:
            return {"ok": True, "result": self._dispatch(op, account, request)}
        except GateError as error:
            return {"ok": False, "error": error.code, "message": str(error)}

    def _dispatch(self, op: str, account: str, request: Json) -> Any:
        ask = _ask(account, request)
        return _HANDLERS[op](self.gate, ask, account, request)


def _none(action: Callable[[], object]) -> None:
    action()


_HANDLERS: dict[str, Callable[[Gate, Ask, str, Json], Any]] = {
    "state": lambda g, a, acct, r: g.state(),
    "kill_switch": lambda g, a, acct, r: g.kill_switch(),
    "pending": lambda g, a, acct, r: _pending(g),
    "settings": lambda g, a, acct, r: g.settings.values(),
    "setting_history": lambda g, a, acct, r: [vars(c) for c in g.settings.history(_str(r, "key"))],
    "step_up_options": lambda g, a, acct, r: g.step_up_options(),
    "verify_passkey": lambda g, a, acct, r: g.verify_passkey(
        _str(r, "credential_id"), _dict(r, "response")
    ),
    "registration_options": lambda g, a, acct, r: g.registration_options(),
    "register_passkey": lambda g, a, acct, r: g.register_passkey(
        _dict(r, "response"), _str(r, "label"), a, _optional(r, "desk_code")
    ),
    "remove_passkey": lambda g, a, acct, r: _none(
        lambda: g.remove_passkey(_str(r, "credential_id"), a)
    ),
    "check_proof": lambda g, a, acct, r: _none(lambda: g.check_proof(_str(r, "purpose"), a)),
    "redeem_view_proof": lambda g, a, acct, r: _none(lambda: _redeem_view_proof(g, r, acct)),
    "decide": lambda g, a, acct, r: _without_token(
        g.decide(_str(r, "id"), r.get("approve") is True, a)
    ),
    "undo": lambda g, a, acct, r: _none(lambda: g.undo(_str(r, "id"), a)),
    "change_setting": lambda g, a, acct, r: g.change_setting(_str(r, "key"), _str(r, "value"), a),
    "revert_setting": lambda g, a, acct, r: g.revert_setting(_str(r, "key"), a),
    "stop": lambda g, a, acct, r: g.stop(_optional(r, "workspace"), a),
    "resume": lambda g, a, acct, r: g.resume(_optional(r, "workspace"), a),
    "control": lambda g, a, acct, r: g.control(_str(r, "action"), _str(r, "target"), a),
    "release_options": lambda g, a, acct, r: g.release_options(
        _str(r, "commit"), _optional(r, "from_commit") or ""
    ),
    "approve_release": lambda g, a, acct, r: g.approve_release(
        _str(r, "credential_id"), _dict(r, "response")
    ),
    "request_approval": lambda g, a, acct, r: _request_approval(g, r, acct),
    "redeem": lambda g, a, acct, r: _none(lambda: _redeem(g, r, acct)),
    "request_batch": lambda g, a, acct, r: _request_batch(g, r, acct),
    "batch": lambda g, a, acct, r: g.batch(_str(r, "id")),
    "decide_batch": lambda g, a, acct, r: _without_tokens(
        g.decide_batch(_str(r, "id"), _list(r, "approve"), a)
    ),
    "collect": lambda g, a, acct, r: {"token": g.collect(_str(r, "id"), acct)},
    "allowlist": lambda g, a, acct, r: [_entry(e) for e in g.allowlist.entries()],
    "allow_contact": lambda g, a, acct, r: _none(
        lambda: g.allow_contact(_str(r, "id"), _str(r, "token"), _dict(r, "action"), acct)
    ),
    "remove_contact": lambda g, a, acct, r: g.remove_contact(_str(r, "address"), a),
    "flag_recipient": lambda g, a, acct, r: _none(
        lambda: g.flag_recipient(_str(r, "address"), _str(r, "flag"), acct)
    ),
    "desk_code": lambda g, a, acct, r: g.desk_code(),
    "reset_step_up": lambda g, a, acct, r: _none(g.reset_step_up),
    "enroll_totp": lambda g, a, acct, r: _none(g.enroll_totp),
}
