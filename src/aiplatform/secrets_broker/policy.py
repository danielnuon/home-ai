"""Who holds which secret (spec 10.9).

A secret's name is ``<namespace>.<name>``, and the namespace alone decides its holders, so the
whole policy is this one table and a review can read it at a glance. Changing it is an R3 change
made at the desk (spec 15.4), never at run time.
"""

import re

OWNER = "{owner}"
"""Stands for the Owner's macOS account, whose name is set when the broker starts."""

HOLDERS: dict[str, frozenset[str]] = {
    # Assistant bot token.
    "assistant": frozenset({"aiagent"}),
    # Gatekeeper bot token, TOTP secret, gate signing key, Twilio and the Owner's phone number.
    "gate": frozenset({"aigate"}),
    # Cloud provider keys and router tokens.
    "egress": frozenset({"aiegress"}),
    # Calendar, email and contacts credentials per account.
    "connect": frozenset({"aiconnect"}),
    # Control Center session-signing key and portal token.
    "portal": frozenset({"aiportal"}),
    # The tool server's and pipeline engine's own service tokens; GitHub tokens (17.19).
    "tools": frozenset({"aitools"}),
    # The router-only MLX worker token: the router and the MLX worker in the Owner's session.
    "mlx": frozenset({"aiegress", OWNER}),
    # Heartbeat ping URL, offsite backup password, paid storage keys: the watchdog and backups.
    "root": frozenset({"root"}),
}

NAME = re.compile(r"^(?P<namespace>[a-z][a-z0-9_]*)\.[a-z0-9][a-z0-9_.-]{0,63}$")


def holders(name: str, owner_account: str) -> frozenset[str]:
    """The macOS accounts that may read the secret ``name``; empty for an unknown namespace."""
    match = NAME.match(name)
    if not match:
        return frozenset()
    accounts = HOLDERS.get(match["namespace"], frozenset())
    return frozenset(owner_account if a == OWNER else a for a in accounts)


def may_read(account: str, name: str, owner_account: str) -> bool:
    """Whether ``account`` holds ``name``."""
    return account in holders(name, owner_account)
