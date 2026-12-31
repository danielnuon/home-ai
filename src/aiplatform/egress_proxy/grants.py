"""Proxy tokens: which network profile a caller may use, and for how long (spec 10.5).

The tool server registers one token per container (or per web fetch) over the proxy's control
socket, and passes it to the container in its proxy URL. The web lookup daemon registers one per
request, for its own profile only. Nobody else may register or revoke tokens; a token names its
profile and task, so the proxy's log ties every byte to a task.
"""

import secrets
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from aiplatform.ipc import Json

MAX_TTL_SECONDS = 24 * 3600


@dataclass(frozen=True)
class Grant:
    """A token's profile, the task it serves, and when it expires."""

    profile: str
    task: str
    expires: float


class Grants:
    """The live tokens, safe to use from several threads."""

    def __init__(self, *, clock: Callable[[], float] = time.time) -> None:
        """Start with no tokens."""
        self._grants: dict[str, Grant] = {}
        self._lock = threading.Lock()
        self._clock = clock

    def issue(self, profile: str, task: str, ttl_seconds: int) -> str:
        """A new token for ``profile``; ``ttl_seconds`` is capped at a day."""
        token = secrets.token_urlsafe(24)
        ttl = min(max(ttl_seconds, 1), MAX_TTL_SECONDS)
        with self._lock:
            self._grants[token] = Grant(profile, task, self._clock() + ttl)
        return token

    def revoke(self, token: str) -> bool:
        """Remove a token; True when it existed."""
        with self._lock:
            return self._grants.pop(token, None) is not None

    def lookup(self, token: str) -> Grant | None:
        """The grant for a live token, or None (an expired token is removed)."""
        with self._lock:
            grant = self._grants.get(token)
            if grant is not None and grant.expires <= self._clock():
                del self._grants[token]
                return None
            return grant


def control_handler(
    grants: Grants,
    allowed_uids: frozenset[int],
    known_profiles: frozenset[str],
    only: Mapping[int, frozenset[str]] | None = None,
) -> Callable[[int, Json], Json]:
    """The control socket's handler: ``issue`` and ``revoke`` for the allowed users only.

    Args:
        grants: The live tokens.
        allowed_uids: Who may ask.
        known_profiles: The policy's network profiles.
        only: The profiles of a user who may not have them all.

    Returns:
        The handler.
    """
    limits = only or {}

    def handle(uid: int, request: Json) -> Json:
        if uid not in allowed_uids:
            return {"ok": False, "error": "forbidden"}
        op = request.get("op")
        if op == "issue":
            profile = str(request.get("profile", ""))
            allowed = limits.get(uid, known_profiles)
            if profile not in known_profiles & allowed or profile == "none":
                return {"ok": False, "error": "unknown_profile"}
            ttl = int(request.get("ttl_seconds", 3600))
            token = grants.issue(profile, str(request.get("task", "")), ttl)
            return {"ok": True, "token": token}
        if op == "revoke":
            return {"ok": grants.revoke(str(request.get("token", "")))}
        return {"ok": False, "error": "unknown_op"}

    return handle
