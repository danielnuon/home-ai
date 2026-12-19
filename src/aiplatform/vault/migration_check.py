"""Validate and count migration manifest entries before vault note generation.

Pure computation: consumes an iterable of (table, row_id, rel, digest) tuples,
rejects duplicates and invalid inputs, and returns per-folder counts.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from .migrate import FOLDERS, MigrationError

_TABLES = frozenset(FOLDERS)
_GENERIC_MESSAGE = "invalid migration entry"
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def manifest(entries: Iterable[tuple[str, str, str, str]]) -> dict[str, int]:
    """Count migration rows and reject duplicate identities and destination collisions.

    Args:
        entries: An iterable of (source_table, row_id, rel, digest) tuples.

    Returns:
        A dict mapping each folder name from FOLDERS to its count of valid entries.

    Raises:
        MigrationError: If an unexpected table is given, row_id or rel is empty,
            a (table, row_id) pair is duplicated, or a rel value repeats
            (case-insensitive, NFC-normalized) across the batch.
    """
    counts: dict[str, int] = {key: 0 for key in FOLDERS}
    seen_pairs: set[tuple[str, str]] = set()
    seen_rels: set[str] = set()

    for table, row_id, rel, _digest in entries:
        if table not in _TABLES:
            raise MigrationError(_GENERIC_MESSAGE)
        if not row_id or not rel:
            raise MigrationError(_GENERIC_MESSAGE)

        rel_key = unicodedata.normalize("NFC", rel).casefold()
        if rel_key in seen_rels:
            raise MigrationError(_GENERIC_MESSAGE)
        seen_rels.add(rel_key)

        pair = (table, row_id)
        if pair in seen_pairs:
            raise MigrationError(_GENERIC_MESSAGE)
        seen_pairs.add(pair)

        counts[table] += 1

    return counts


def verify_readback(
    expected: Iterable[tuple[str, str, str, str]],
    observed: Iterable[tuple[str, str, str, str]],
) -> dict[str, int]:
    """Verify migration results by exact identity, destination and digest.

    Materializes both inputs, validates each via manifest, checks every digest
    is exactly 64 lowercase hex characters, and requires exact equality of all
    entries independent of order.

    Args:
        expected: An iterable of (table, row_id, rel, digest) tuples.
        observed: An iterable of (table, row_id, rel, digest) tuples.

    Returns:
        A dict mapping each folder name from FOLDERS to its count of expected entries.

    Raises:
        MigrationError: If any digest is invalid, entries differ, or duplicates
            are found. The message is generic and omits all data.
    """
    exp_list = list(expected)
    obs_list = list(observed)

    for entry in exp_list + obs_list:
        if not _HEX64.fullmatch(entry[3]):
            raise MigrationError(_GENERIC_MESSAGE)

    manifest(exp_list)
    manifest(obs_list)

    exp_set = set(exp_list)
    obs_set = set(obs_list)

    if exp_set != obs_set:
        raise MigrationError(_GENERIC_MESSAGE)

    return manifest(exp_list)
