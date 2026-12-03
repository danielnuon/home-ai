"""The audit logger's two sockets (spec 5.4, C11).

- ``audit.sock`` (write): any local user may append an event. The record's ``service`` is the
  caller's account name from the peer user ID, so a service cannot write as another one.
- ``audit-query.sock`` (read-only, masked): only the Control Center's account and root may read.
  Answers leave out ``args_masked`` and ``detail``.
"""

import json
import pwd
from collections.abc import Callable
from pathlib import Path

from aiplatform.audit_logger.chain import MASKED_FIELDS, Anchor, Json, check_event, verify_lines
from aiplatform.audit_logger.log import AuditLog, complete_lines

QUERY_USERS = frozenset({"aiportal", "root"})
MAX_QUERY_LIMIT = 500


def user_of_uid(uid: int) -> str:
    """The account name for a user ID, or the number itself when it has no account."""
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


class AuditWriter:
    """Handles the write socket."""

    def __init__(self, log: AuditLog, *, user_of: Callable[[int], str] = user_of_uid) -> None:
        """Write to this log, naming callers with ``user_of``."""
        self._log = log
        self._user_of = user_of

    def handle(self, uid: int, request: Json) -> Json:
        """Append ``request["event"]`` as the caller's record."""
        if request.get("op") != "append":
            return {"ok": False, "error": "bad_request"}
        event = request.get("event")
        refused = check_event(event)
        if refused or not isinstance(event, dict):
            return {"ok": False, "error": refused or "not_an_object"}
        record = self._log.append(self._user_of(uid), event)
        return {"ok": True, "seq": record["seq"]}


def _matches(record: Json, request: Json) -> bool:
    after = request.get("after_seq", 0)
    return (
        record.get("seq", 0) > after
        and request.get("event") in {None, record.get("event")}
        and request.get("service") in {None, record.get("service")}
    )


class AuditQuery:
    """Handles the read-only query socket."""

    def __init__(self, log: AuditLog, *, user_of: Callable[[int], str] = user_of_uid) -> None:
        """Answer from this log, allowing only `QUERY_USERS`."""
        self._log = log
        self._user_of = user_of

    def handle(self, uid: int, request: Json) -> Json:
        """Answer ``query``, ``anchor`` or ``verify``."""
        if self._user_of(uid) not in QUERY_USERS:
            return {"ok": False, "error": "denied"}
        op = request.get("op")
        if op == "anchor":
            return {"ok": True, **self._log.anchor()}
        if op == "verify":
            return self._verify(request)
        if op == "query":
            return self._query(request)
        return {"ok": False, "error": "bad_request"}

    def _verify(self, request: Json) -> Json:
        text = request.get("anchor")
        try:
            anchor = Anchor.parse(text) if isinstance(text, str) else None
        except ValueError:
            return {"ok": False, "error": "bad_anchor"}
        result = verify_lines(complete_lines(self._log.path), anchor)
        return {
            "ok": True,
            "verified": result.ok,
            "records": result.records,
            "error": result.error,
            "line": result.line,
        }

    def _query(self, request: Json) -> Json:
        limit = request.get("limit", 100)
        if not isinstance(limit, int) or not 0 < limit <= MAX_QUERY_LIMIT:
            return {"ok": False, "error": "bad_limit"}
        found: list[Json] = []
        for line in complete_lines(self._log.path):
            record = json.loads(line)
            if _matches(record, request):
                found.append({k: v for k, v in record.items() if k not in MASKED_FIELDS})
                if len(found) == limit:
                    break
        return {"ok": True, "records": found}


def default_paths() -> tuple[Path, Path, Path]:
    """The log, write socket and query socket on the Mac (spec 5.4, 5.5)."""
    return (
        Path("/var/log/aiplatform/audit/audit.jsonl"),
        Path("/var/aiplatform/run/audit.sock"),
        Path("/var/aiplatform/run/audit-query.sock"),
    )
