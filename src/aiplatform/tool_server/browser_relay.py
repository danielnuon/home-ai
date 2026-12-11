"""The browser session relay's guard (spec 10.7; Phase 15.4). Off by default.

Decision 243. With ``browser.session_relay`` on, an agent may drive a dedicated Chrome profile in
the Owner session, but only on sites the Owner listed. Every relay step passes ``check``:

- relay off, an unknown action, or a URL that is not plain ``https`` to a listed host: deny;
- a host that is, or is under, a built-in primary-email, sign-in or payment domain, or a listed
  site whose category is excluded (banking, brokerage, payments, primary email): deny, whatever
  the list says (spec 10.7 "excluded by policy", ``policy.yaml`` never list);
- a state-changing step (submit, purchase, send, settings change, upload, sign-in): ask the gate;
- reading steps (open, read, scroll, screenshot): allow.

Hosts are compared exactly after lower-casing: no IP literals, ports, user info, punycode or
non-ASCII names, so a look-alike host never matches a listed one. CAPTCHA and second factors are
never bypassed; the relay hands that step to the Owner. The Chrome driver itself is not built.
"""

import re
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit

RELAY_SETTING = "browser.session_relay"

READING = frozenset({"open", "read", "scroll", "screenshot"})
STATE_CHANGING = frozenset({"submit", "purchase", "send", "settings_change", "upload", "sign_in"})

CATEGORIES = frozenset(
    {"shopping", "travel", "utilities", "government", "news", "work", "other"}
    | {"banking", "brokerage", "payments", "primary_email"}
)
EXCLUDED_CATEGORIES = frozenset({"banking", "brokerage", "payments", "primary_email"})

EXCLUDED_DOMAINS = frozenset(
    {
        "accounts.google.com",
        "mail.google.com",
        "gmail.com",
        "outlook.live.com",
        "outlook.office.com",
        "outlook.office365.com",
        "login.live.com",
        "login.microsoftonline.com",
        "mail.yahoo.com",
        "icloud.com",
        "appleid.apple.com",
        "paypal.com",
        "venmo.com",
        "cash.app",
        "zellepay.com",
    }
)
"""Refused with every subdomain, even if the Owner lists them."""

HOST = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")


class Verdict(StrEnum):
    """What the relay may do with a step."""

    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass(frozen=True)
class Site:
    """One site the Owner listed: an exact host and its category."""

    host: str
    category: str


@dataclass(frozen=True)
class Decision:
    """A verdict and why."""

    verdict: Verdict
    reason: str


def host_of(url: object) -> str | None:
    """The lower-case host of a plain ``https`` URL, or None for anything else.

    Refused: other schemes, user info, any explicit port, IP literals, ``xn--`` labels, non-ASCII
    or malformed names, a trailing dot, control characters or spaces anywhere in the URL.

    Args:
        url: The URL as given.

    Returns:
        The host, or None.
    """
    if not isinstance(url, str) or not url.isascii() or len(url) > 2048:
        return None
    if any(ch <= " " or ch in {"\x7f", "\\"} for ch in url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != "https" or port is not None or "@" in parts.netloc:
        return None
    host = parts.netloc.lower()
    if not HOST.fullmatch(host) or any(label.startswith("xn--") for label in host.split(".")):
        return None
    return host


def excluded_host(host: str) -> bool:
    """Whether ``host`` is, or is under, one of ``EXCLUDED_DOMAINS``."""
    return any(host == domain or host.endswith("." + domain) for domain in EXCLUDED_DOMAINS)


def _refusal(action: object, host: str | None, enabled: bool, sites: tuple[Site, ...]) -> str:
    """Why a step is denied, or ``""``; the first failing check in the module's order wins.

    Args:
        action: The step's action name.
        host: ``host_of`` the step's URL.
        enabled: Whether ``browser.session_relay`` is on.
        sites: The Owner's list.

    Returns:
        The reason, or ``""``.
    """
    site = next((s for s in sites if s.host == host), None) if host else None
    category = site.category if site else ""
    checks = (
        (not enabled, "the browser session relay is off"),
        (action not in READING | STATE_CHANGING, f"unknown relay action {action!r}"),
        (host is None, "only plain https URLs to a listed site"),
        (host is not None and excluded_host(host), f"{host} is excluded by policy"),
        (site is None, f"{host} is not on the Owner's list"),
        (
            category not in CATEGORIES or category in EXCLUDED_CATEGORIES,
            f"{category!r} sites are excluded by policy",
        ),
    )
    return next((reason for failed, reason in checks if failed), "")


def check(action: object, url: object, *, enabled: bool, sites: tuple[Site, ...]) -> Decision:
    """Decide one relay step; see the module docstring for the order.

    Args:
        action: The step's action name.
        url: The page the step acts on.
        enabled: Whether ``browser.session_relay`` is on.
        sites: The Owner's list.

    Returns:
        The decision.
    """
    host = host_of(url)
    refusal = _refusal(action, host, enabled, sites)
    if refusal:
        return Decision(Verdict.DENY, refusal)
    if action in STATE_CHANGING:
        return Decision(Verdict.ASK, f"{action} on {host} needs approval")
    return Decision(Verdict.ALLOW, f"{action} on a listed site")
