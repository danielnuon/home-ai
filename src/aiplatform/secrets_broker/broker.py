"""The broker's request handler (spec 10.9, C10).

The caller's account comes from the socket's peer user ID. The policy is checked before the store
is read, so a caller that is not a holder learns nothing, not even whether the secret exists.
Every request is audited by name and decision; a value is never logged.
"""

from collections.abc import Callable

from aiplatform.audit_logger.client import AuditSink
from aiplatform.audit_logger.server import user_of_uid
from aiplatform.ipc import Json
from aiplatform.secrets_broker.policy import may_read
from aiplatform.secrets_broker.store import SecretStore, StoreUnavailableError


class _NoAudit:
    def emit(self, event: Json) -> bool:
        del event
        return False


class SecretsBroker:
    """Answers ``{"op": "get", "name": ...}`` for the secret's holders only."""

    def __init__(
        self,
        store: SecretStore,
        *,
        owner_account: str = "owner",
        audit: AuditSink | None = None,
        user_of: Callable[[int], str] = user_of_uid,
    ) -> None:
        """Serve secrets from ``store``; ``owner_account`` is the Owner's macOS account name."""
        self._store = store
        self._owner = owner_account
        self._audit = audit or _NoAudit()
        self._user_of = user_of

    def handle(self, uid: int, request: Json) -> Json:
        """Answer one request from the process running as ``uid``."""
        name = request.get("name")
        if request.get("op") != "get" or not isinstance(name, str):
            return {"ok": False, "error": "bad_request"}
        account = self._user_of(uid)
        if not may_read(account, name, self._owner):
            self._record(account, name, "deny")
            return {"ok": False, "error": "denied"}
        try:
            value = self._store.get(name)
        except StoreUnavailableError:
            self._record(account, name, "allow", "unavailable")
            return {"ok": False, "error": "unavailable"}
        if value is None:
            self._record(account, name, "allow", "not_found")
            return {"ok": False, "error": "not_found"}
        self._record(account, name, "allow", "ok")
        return {"ok": True, "value": value}

    def _record(self, account: str, name: str, decision: str, result: str = "refused") -> None:
        self._audit.emit(
            {
                "event": "secret_read",
                "component": "secrets-broker",
                "actor": {"account": account},
                "target": name,
                "decision": decision,
                "result": result,
            }
        )
