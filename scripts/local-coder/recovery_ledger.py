"""Mark only the failed factory receipts after recovery is confirmed.

This module provides a pure projection to mark specific merge records
as reverted after a rollback is independently confirmed. It validates
all inputs and returns a new tuple of MergeRecord objects with the
specified receipts marked reverted.
"""

import dataclasses
from collections.abc import Iterable

import merge_policy

_TUPLE_LEN = 2


def _validate_target_pair(target: object) -> tuple[str, str]:
    """Validate a single target pair is a two-string tuple."""
    if not isinstance(target, tuple) or len(target) != _TUPLE_LEN:
        raise ValueError("Invalid target pair")
    sha, item = target
    if not isinstance(sha, str) or not isinstance(item, str):
        raise ValueError("Invalid target pair")
    return (sha, item)


def _validate_targets(targets: list[tuple[str, str]]) -> None:
    """Validate targets have no duplicates and valid structure."""
    seen_sha: set[str] = set()
    seen_item: set[str] = set()
    for sha, item in targets:
        if sha in seen_sha:
            raise ValueError("Duplicate sha in targets")
        seen_sha.add(sha)
        if item in seen_item:
            raise ValueError("Duplicate item in targets")
        seen_item.add(item)


def _validate_identity(
    sha: str,
    item: str,
    sha_set: set[str],
    item_set: set[str],
    merge_keys: set[tuple[str, str]],
) -> None:
    """Validate identity against merge records."""
    in_sha = sha in sha_set
    in_item = item in item_set
    in_pair = (sha, item) in merge_keys
    if not in_sha and not in_item:
        raise ValueError("Unknown identity")
    if in_sha and not in_item:
        raise ValueError("Partial identity")
    if not in_sha and in_item:
        raise ValueError("Partial identity")
    if in_sha and in_item and not in_pair:
        raise ValueError("Mismatched identity")


def _validate_source_records(
    merges_list: list[merge_policy.MergeRecord],
) -> None:
    """Validate source records before building lookup sets.

    Only accept nonblank str sha and item and bool reverted.
    Reject duplicate SHA, duplicate item, repeated identical row
    or ambiguous unrelated row via fixed ValueError without data.
    """
    seen_sha: set[str] = set()
    seen_item: set[str] = set()
    seen_rows: set[tuple[str, str]] = set()
    for record in merges_list:
        sha = record.sha
        item = record.item
        reverted = record.reverted
        if not isinstance(sha, str) or not sha:
            raise ValueError("Invalid source record")
        if not isinstance(item, str) or not item:
            raise ValueError("Invalid source record")
        if not isinstance(reverted, bool):
            raise ValueError("Invalid source record")
        if sha in seen_sha:
            raise ValueError("Invalid source record")
        seen_sha.add(sha)
        if item in seen_item:
            raise ValueError("Invalid source record")
        seen_item.add(item)
        row_key = (sha, item)
        if row_key in seen_rows:
            raise ValueError("Invalid source record")
        seen_rows.add(row_key)


def marked(
    merges: Iterable[merge_policy.MergeRecord],
    targets: Iterable[tuple[str, str]],
) -> tuple[merge_policy.MergeRecord, ...]:
    """Mark the given targets as reverted in the merge history.

    Targets are exact ``(commit_sha, item_id)`` pairs, newest first,
    drawn from the already reviewed release.  Returns the original
    merge order preserving every field except ``reverted=True`` on the
    listed receipts.  Already reverted targets remain reverted.

    Args:
        merges: The full merge history, oldest first.
        targets: Exact ``(sha, item)`` pairs to mark reverted.

    Returns:
        The merge records with targets marked reverted, in original order.

    Raises:
        ValueError: On empty targets, duplicate sha or item in targets,
            unknown identity, partial identity, mismatched identity,
            or non-tuple target pair.
    """
    merges_list = list(merges)
    _validate_source_records(merges_list)
    targets_list = list(targets)

    if not targets_list:
        raise ValueError("Empty target list")

    # Validate and normalize target pairs
    validated: list[tuple[str, str]] = []
    for target in targets_list:
        validated.append(_validate_target_pair(target))

    _validate_targets(validated)

    # Build lookup sets from merges
    merge_keys = {(r.sha, r.item) for r in merges_list}
    sha_set = {r.sha for r in merges_list}
    item_set = {r.item for r in merges_list}

    # Validate each target identity
    for sha, item in validated:
        _validate_identity(sha, item, sha_set, item_set, merge_keys)

    # Apply the revert marking
    target_set = {(sha, item) for sha, item in validated}
    result: list[merge_policy.MergeRecord] = []
    for record in merges_list:
        if (record.sha, record.item) in target_set:
            result.append(dataclasses.replace(record, reverted=True))
        else:
            result.append(record)

    return tuple(result)
