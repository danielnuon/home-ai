"""The gate's socket: who may ask what (spec 10.13).

The caller's account comes from the socket's peer user ID, which it cannot forge:

- `aiportal` (Brain) acts for the Owner, whose identity Brain checked (tailnet login, session,
  CSRF). Its asks go through the `control_center` channel, so loosening and class C need a passkey.
- `aitools` (tool server and pipeline engine) may request approvals, redeem tokens and read the
  kill switch. It can never decide, change a setting or resume.
- `root` is the desk CLI (`aigate`, run with `sudo`, which asks for the administrator password):
  the `cli` channel, plus desk codes, the step-up reset and TOTP enrollment.

Any other account, and any op not in its row, is refused and audited.
"""

from collections.abc import Callable
from typing import Any

from aiplatform.approval_gate.gate import Ask, Gate, GateError
from aiplatform.audit_logger.server import user_of_uid
from aiplatform.ipc import Json

PORTAL, TOOLS, ROOT = "aiportal", "aitools", "root"

OPS: dict[str, frozenset[str]] = {
    "state": frozenset({PORTAL, ROOT}),
    "kill_switch": frozenset({PORTAL, TOOLS, ROOT}),
    "pending": frozenset({PORTAL, ROOT}),
    "settings": frozenset({PORTAL, ROOT}),
    "setting_history": frozenset({PORTAL, ROOT}),
    "step_up_options": frozenset({PORTAL}),
    "verify_passkey": frozenset({PORTAL}),
    "registration_options": frozenset({PORTAL}),
    "register_passkey": frozenset({PORTAL}),
    "remove_passkey": frozenset({PORTAL, ROOT}),
    "check_proof": frozenset({PORTAL}),
    "decide": frozenset({PORTAL, ROOT}),
    "undo": frozenset({PORTAL, ROOT}),
    "change_setting": frozenset({PORTAL, ROOT}),
    "revert_setting": frozenset({PORTAL, ROOT}),
    "stop": frozenset({PORTAL, TOOLS, ROOT}),
    "resume": frozenset({PORTAL, ROOT}),
    "control": frozenset({PORTAL, ROOT}),
    "release_options": frozenset({PORTAL}),
    "approve_release": frozenset({PORTAL}),
    "request_approval": frozenset({TOOLS}),
    "redeem": frozenset({TOOLS}),
    "desk_code": frozenset({ROOT}),
    "reset_step_up": frozenset({ROOT}),
    "enroll_totp": frozenset({ROOT}),
}
"""Each op and the accounts that may call it. `aitools` may stop (an S1 incident, spec 17.9)."""


def _ask(account: str, request: Json) -> Ask:
    if account == ROOT:
        return Ask("cli", "root")
    return Ask("control_center", "owner", request.get("proof"))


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
    "pending": lambda g, a, acct, r: [dict(row) for row in g.approvals.pending()],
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
    "decide": lambda g, a, acct, r: g.decide(_str(r, "id"), r.get("approve") is True, a),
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
    "request_approval": lambda g, a, acct, r: g.request_approval(_dict(r, "action"), acct),
    "redeem": lambda g, a, acct, r: _none(
        lambda: g.redeem(_str(r, "id"), _str(r, "token"), _dict(r, "action"), acct)
    ),
    "desk_code": lambda g, a, acct, r: g.desk_code(),
    "reset_step_up": lambda g, a, acct, r: _none(g.reset_step_up),
    "enroll_totp": lambda g, a, acct, r: _none(g.enroll_totp),
}
