"""Canonical JSON and the action hash (spec 11.3, steps 2 and 7).

The same action always gives the same bytes: keys sorted, no spaces, UTF-8, no NaN. The hash of
those bytes is what an approval and its token are bound to, so a changed argument, however small,
is a different action.
"""

import hashlib
import json
from typing import Any


def canonical_json(value: Any) -> bytes:
    """The canonical bytes of a JSON value.

    Args:
        value: Any JSON-serializable value.

    Returns:
        UTF-8 bytes with sorted keys and no insignificant whitespace.
    """
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def action_hash(action: dict[str, Any]) -> str:
    """The SHA-256 of an action's canonical JSON, as lowercase hex."""
    return hashlib.sha256(canonical_json(action)).hexdigest()


def token_hash(token: str) -> str:
    """How a secret token is stored: its SHA-256, so `gate.db` never holds a usable token."""
    return hashlib.sha256(token.encode()).hexdigest()
