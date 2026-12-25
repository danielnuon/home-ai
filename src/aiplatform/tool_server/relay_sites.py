"""Read the Owner's site list for the browser relay guard.

The relay's guard takes a tuple of ``Site``; this reads that tuple from the
Owner's file. It turns nothing on and no code calls it yet.
"""

import json
import os
import stat
from pathlib import Path

from .browser_relay import CATEGORIES, EXCLUDED_CATEGORIES, Site, excluded_host, host_of

VERSION = 1
MAX_BYTES = 100_000
MAX_SITES = 200


class SiteListError(ValueError):
    """Raised when the site list is malformed or invalid."""


def _object_pairs_hook(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Refuse repeated keys in JSON objects."""
    seen: dict[str, object] = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"repeated key: {key!r}")
        seen[key] = value
    return seen


def _validate_site(entry: object, idx: int) -> Site:
    """Validate a single site entry dict and return a ``Site``.

    Raises ``SiteListError`` on any validation failure.
    """
    if not isinstance(entry, dict):
        raise SiteListError(f"site {idx} is not an object")

    if set(entry.keys()) != {"host", "category"}:
        raise SiteListError(
            f"site {idx}: expected keys {{'host', 'category'}}, got {set(entry.keys())}"
        )

    host = entry["host"]
    category = entry["category"]

    if not isinstance(host, str):
        raise SiteListError(f"site {idx}: host is not text")

    if not isinstance(category, str):
        raise SiteListError(f"site {idx}: category is not text")

    if category not in CATEGORIES:
        raise SiteListError(f"site {idx}: category {category!r} not in CATEGORIES")

    if category in EXCLUDED_CATEGORIES:
        raise SiteListError(f"site {idx}: category {category!r} is excluded by policy")

    verification = host_of(f"https://{host}/")
    if verification != host:
        raise SiteListError(f"site {idx}: host {host!r} fails host_of check")

    if excluded_host(host):
        raise SiteListError(f"site {idx}: host {host!r} is excluded by policy")

    return Site(host=host, category=category)


def parse_sites(text: str) -> tuple[Site, ...]:
    """Parse a JSON site list and return a tuple of ``Site`` objects.

    The JSON must have exactly ``{"version": 1, "sites": [...]}`` where
    each site has exactly ``{"host": str, "category": str}``.  Raises
    ``SiteListError`` for any other shape, wrong version, duplicate keys,
    duplicate hosts, excluded categories or domains, or any other
    validation failure.

    Args:
        text: The JSON text from the Owner's file.

    Returns:
        A tuple of validated ``Site`` objects in order.

    Raises:
        SiteListError: If the text is malformed or contains invalid data.
    """
    try:
        data = json.loads(text, object_pairs_hook=_object_pairs_hook)
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        raise SiteListError(f"invalid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise SiteListError("JSON root is not an object")

    if set(data.keys()) != {"version", "sites"}:
        raise SiteListError(f"expected keys {{'version', 'sites'}}, got {set(data.keys())}")

    version = data["version"]
    if not isinstance(version, int) or isinstance(version, bool) or version != 1:
        raise SiteListError(f"version must be int 1, got {version!r}")

    sites_raw = data["sites"]
    if not isinstance(sites_raw, list):
        raise SiteListError("sites is not a list")

    if len(sites_raw) > MAX_SITES:
        raise SiteListError(f"too many sites: {len(sites_raw)} > {MAX_SITES}")

    seen_hosts: set[str] = set()
    result: list[Site] = []

    for idx, entry in enumerate(sites_raw):
        site = _validate_site(entry, idx)
        host_lower = site.host
        if host_lower in seen_hosts:
            raise SiteListError(f"site {idx}: repeated host {host_lower!r}")
        seen_hosts.add(host_lower)
        result.append(site)

    return tuple(result)


def load_sites(path: Path, owner_uid: int) -> tuple[Site, ...]:
    """Load and parse the Owner's site list from *path*.

    Opens the file with ``O_NOFOLLOW | O_NONBLOCK``.  The file must be a
    regular file with one link, owned by ``owner_uid`` or root, not
    writable by group or others, and at most ``MAX_BYTES``.  A missing
    file returns an empty tuple.  Any other problem raises ``SiteListError``.

    Args:
        path: The file path to read.
        owner_uid: The Owner's UID.

    Returns:
        A tuple of validated ``Site`` objects, or ``()`` if the file is
        missing.

    Raises:
        SiteListError: If the file exists but is invalid or inaccessible.
    """
    try:
        fd = os.open(
            path,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        )
    except FileNotFoundError:
        return ()
    except OSError as exc:
        raise SiteListError(f"cannot open {path}") from exc

    try:
        st = os.fstat(fd)

        # Must be a regular file
        if not stat.S_ISREG(st.st_mode):
            raise SiteListError(f"{path} is not a regular file")

        # Must have exactly one link
        if st.st_nlink != 1:
            raise SiteListError(f"{path} has {st.st_nlink} links")

        # Owned by owner_uid or root
        if st.st_uid not in (owner_uid, 0):
            raise SiteListError(f"{path} owned by uid {st.st_uid}, expected {owner_uid} or 0")

        # Not writable by group or others
        if st.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise SiteListError(f"{path} is group/world writable")

        # At most MAX_BYTES
        if st.st_size > MAX_BYTES:
            raise SiteListError(f"{path} is {st.st_size} bytes, exceeds {MAX_BYTES}")

        data = os.read(fd, MAX_BYTES + 1)
    finally:
        os.close(fd)

    if len(data) > MAX_BYTES:
        raise SiteListError(f"file exceeds {MAX_BYTES} bytes")

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SiteListError(f"cannot decode {path}: {exc}") from exc

    return parse_sites(text)
