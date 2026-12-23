"""Validate and count migration manifest entries before vault note generation.

Pure computation: consumes an iterable of (table, row_id, rel, digest) tuples,
rejects duplicates and invalid inputs, and returns per-folder counts.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping

from .migrate import FOLDERS, MigrationError, render, slug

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
        MigrationError: If an entry has wrong arity, non-string fields, an
            unexpected table, a whitespace-only row_id or rel, a duplicate
            identity, or a rel value repeats (case-insensitive, NFC-normalized)
            across the batch.
    """
    counts: dict[str, int] = {key: 0 for key in FOLDERS}
    seen_pairs: set[tuple[str, str]] = set()
    seen_rels: set[str] = set()

    for entry in entries:
        if not isinstance(entry, tuple) or len(entry) != 4:
            raise MigrationError(_GENERIC_MESSAGE) from None
        table, row_id, rel, _digest = entry
        if not isinstance(table, str) or not isinstance(row_id, str):
            raise MigrationError(_GENERIC_MESSAGE) from None
        if not isinstance(rel, str):
            raise MigrationError(_GENERIC_MESSAGE) from None
        if table not in _TABLES:
            raise MigrationError(_GENERIC_MESSAGE) from None
        if not row_id.strip() or not rel.strip():
            raise MigrationError(_GENERIC_MESSAGE) from None

        rel_key = unicodedata.normalize("NFC", rel).casefold()
        if rel_key in seen_rels:
            raise MigrationError(_GENERIC_MESSAGE) from None
        seen_rels.add(rel_key)

        pair = (table, row_id)
        if pair in seen_pairs:
            raise MigrationError(_GENERIC_MESSAGE) from None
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
        if not isinstance(entry, tuple) or len(entry) != 4:
            raise MigrationError(_GENERIC_MESSAGE) from None
        table, row_id, rel, digest = entry
        if not isinstance(table, str) or not isinstance(row_id, str):
            raise MigrationError(_GENERIC_MESSAGE) from None
        if not isinstance(rel, str) or not isinstance(digest, str):
            raise MigrationError(_GENERIC_MESSAGE) from None
        if not row_id.strip() or not rel.strip():
            raise MigrationError(_GENERIC_MESSAGE) from None
        if not _HEX64.fullmatch(digest):
            raise MigrationError(_GENERIC_MESSAGE) from None

    counts = manifest(exp_list)
    manifest(obs_list)

    exp_set = set(exp_list)
    obs_set = set(obs_list)

    if exp_set != obs_set:
        raise MigrationError(_GENERIC_MESSAGE) from None

    return counts


def prepare_notes(
    rows: Iterable[tuple[str, Mapping[str, object]]],
) -> list[tuple[str, str, str, str]]:
    """Render the complete already classified migration batch in stable order.

    Inputs are already class-checked, normalized internal rows from the
    reviewer's database adapter. Returns tuples (table, row_id, rel, full_text)
    for every row.

    Args:
        rows: An iterable of (table, row) tuples where row is a Mapping
            with at least "id", "domain", and either "title" or "name".

    Returns:
        A sorted list of (table, row_id, rel, full_text) tuples.

    Raises:
        MigrationError: If a row has a missing, None, empty or whitespace-only
            id, or if render refuses a restricted domain. The message is
            generic and omits all note text.
    """
    materialized = list(rows)

    # First pass: collect all asset slugs so obligations may precede assets.
    asset_slugs: dict[str, str] = {}
    for table, row in materialized:
        if table == "assets":
            row_id = row.get("id")
            if row_id is None or not str(row_id).strip():
                raise MigrationError(_GENERIC_MESSAGE) from None
            name = str(row.get("name", ""))
            asset_slugs[str(row_id)] = slug(name, str(row_id))

    # Second pass: render every row.
    results: list[tuple[str, str, str, str]] = []
    for table, row in materialized:
        row_id = row.get("id")
        if row_id is None or not str(row_id).strip():
            raise MigrationError(_GENERIC_MESSAGE) from None
        if table not in _TABLES:
            raise MigrationError(_GENERIC_MESSAGE) from None
        row_id_str = str(row_id)
        try:
            rel, full_text = render(table, row, asset_slugs=asset_slugs)
        except (KeyError, ValueError, MigrationError):
            raise MigrationError(_GENERIC_MESSAGE) from None
        results.append((table, row_id_str, rel, full_text))

    # Validate all identities and rels via manifest before returning.
    manifest(results)

    # Sort by table and row_id.
    results.sort(key=lambda x: (x[0], x[1]))

    return results


def dry_run_summary(
    notes: Iterable[tuple[str, str, str, str]],
) -> dict[str, object]:
    """Summarise a dry run: counts per table, total rows and byte size.

    Materialises the iterable once, validates every entry via
    :func:`manifest`, and computes the UTF-8 byte length of each text
    field.  Returns a summary dict that deliberately omits rels, names,
    content, exception details and timestamps.

    Args:
        notes: An iterable of (table, row_id, rel, text) tuples.

    Returns:
        A dict with keys ``version`` (always ``1``), ``counts`` (a dict
        mapping each folder name to its row count), ``total`` (the
        number of rows), and ``bytes`` (the sum of UTF-8 encoded
        lengths of every text field).

    Raises:
        MigrationError: If any entry is invalid (unexpected table,
            empty row_id or rel, duplicate identity, or duplicate rel),
            the text is not a string, or UTF-8 encoding fails.
    """
    materialized = list(notes)
    counts = manifest(materialized)

    total = sum(counts.values())
    byte_total = 0
    for _, _, _, text in materialized:
        if not isinstance(text, str):
            raise MigrationError(_GENERIC_MESSAGE) from None
        try:
            byte_total += len(text.encode("utf-8"))
        except UnicodeEncodeError:
            raise MigrationError(_GENERIC_MESSAGE) from None

    return {
        "version": 1,
        "counts": counts,
        "total": total,
        "bytes": byte_total,
    }


def check_notes(
    notes: Iterable[tuple[str, str, str, str]],
    read_text: Callable[[str], str],
) -> dict[str, int]:
    """Verify readback from a supplied restricted interface against rendered notes.

    Validates the entire manifest before invoking the injected reader.
    Computes sha256 UTF-8 hex of each expected text, calls read_text(rel)
    once per rel, computes the observed digest, and uses verify_readback
    to confirm integrity. Returns per-table counts.

    Args:
        notes: An iterable of (table, row_id, rel, rendered_text) tuples.
        read_text: A callable that accepts a rel string and returns the
            text read back from the restricted interface.

    Returns:
        A dict mapping each folder name from FOLDERS to its count of
        verified entries.

    Raises:
        MigrationError: If any entry is invalid (propagated from manifest
            or verify_readback), the rendered text is not a string, or
            UTF-8 encoding fails.  Any exception raised by read_text
            passes through unchanged.
    """
    from hashlib import sha256

    materialized = list(notes)
    manifest(materialized)

    expected: list[tuple[str, str, str, str]] = []

    for table, row_id, rel, text in materialized:
        if not isinstance(text, str):
            raise MigrationError(_GENERIC_MESSAGE) from None
        try:
            expected_digest = sha256(text.encode("utf-8")).hexdigest()
        except (UnicodeEncodeError, UnicodeDecodeError):
            raise MigrationError(_GENERIC_MESSAGE) from None
        expected.append((table, row_id, rel, expected_digest))

    observed: list[tuple[str, str, str, str]] = []

    for table, row_id, rel, _text in materialized:
        read_back = read_text(rel)
        if not isinstance(read_back, str):
            raise MigrationError(_GENERIC_MESSAGE) from None
        try:
            observed_digest = sha256(read_back.encode("utf-8")).hexdigest()
        except (UnicodeEncodeError, UnicodeDecodeError):
            raise MigrationError(_GENERIC_MESSAGE) from None
        observed.append((table, row_id, rel, observed_digest))

    return verify_readback(expected, observed)
