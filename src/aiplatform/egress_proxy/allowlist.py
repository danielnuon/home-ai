"""Which destinations a network profile allows (spec 10.5, 22.2)."""

import ipaddress
import socket
from collections.abc import Callable

from aiplatform.policy import Policy

type Resolver = Callable[[str, int], list[str]]

CONNECT_PORTS = frozenset({443})
HTTP_PORTS = frozenset({80})
HTTP_METHODS = frozenset({"GET", "HEAD"})


def normalize_host(host: str) -> str:
    """Lower case, without a trailing dot or brackets."""
    return host.strip().strip("[]").rstrip(".").lower()


def is_ip_literal(host: str) -> bool:
    """True for an IPv4 or IPv6 address written as the host."""
    try:
        ipaddress.ip_address(normalize_host(host))
    except ValueError:
        return False
    return True


def _matches(host: str, pattern: str) -> bool:
    pattern = normalize_host(pattern)
    if pattern == "*":
        return True
    if pattern.startswith("*."):
        return host.endswith(pattern[1:])
    return host == pattern


def _excluded(host: str, excluded: tuple[str, ...]) -> bool:
    return any(host == e or host.endswith("." + e) for e in map(normalize_host, excluded))


def host_allowed(policy: Policy, profile: str, host: str) -> str | None:
    """The reason ``host`` is refused for ``profile``, or None when the profile allows it.

    Args:
        policy: The loaded policy.
        profile: The caller's network profile.
        host: The destination host name.

    Returns:
        A refusal reason, or None.
    """
    host = normalize_host(host)
    if not host:
        return "no destination host"
    if is_ip_literal(host):
        return "destinations must be named, not IP addresses"
    patterns = policy.profile_hosts(profile)
    if not any(_matches(host, pattern) for pattern in patterns):
        return f"{host} is not in network profile {profile}"
    if profile == "research" and _excluded(host, policy.research_exclude):
        return f"{host} is excluded from research"
    return None


def address_allowed(address: str) -> bool:
    """True only for a public unicast address (no loopback, private, tailnet or link-local)."""
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def system_resolver(host: str, port: int) -> list[str]:
    """Every address ``host`` resolves to."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})


def resolve_public(host: str, port: int, resolver: Resolver = system_resolver) -> list[str]:
    """The addresses to connect to, refusing a name that resolves to any non-public address.

    One private answer refuses the whole name, so a host cannot point part of its answers at the
    home network or the Mac itself (DNS rebinding). The proxy connects to these checked
    addresses, never resolving again.

    Args:
        host: The allowed host name.
        port: The destination port.
        resolver: How names are resolved (replaced in tests).

    Returns:
        The public addresses.

    Raises:
        PermissionError: The name resolves to nothing, or to a non-public address.
    """
    try:
        addresses = resolver(host, port)
    except OSError as exc:
        msg = f"{host} does not resolve"
        raise PermissionError(msg) from exc
    if not addresses:
        msg = f"{host} does not resolve"
        raise PermissionError(msg)
    bad = [a for a in addresses if not address_allowed(a)]
    if bad:
        msg = f"{host} resolves to a non-public address ({bad[0]})"
        raise PermissionError(msg)
    return addresses
