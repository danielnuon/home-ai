"""Compare mutation results for tests-only changes without a vacuous pass.

The ``improves`` function checks whether a proposed mutation report strictly
improves on a base report: same non-empty mutant set, valid boolean kill
values, a strictly higher kill count, and a kill rate meeting the gate
threshold.
"""

import graphlib
from collections.abc import Iterable, Mapping

from mutate import DEFAULT_MIN_SCORE

_RoleEntry = tuple[str, tuple[str, ...]]


def improves(
    base: Mapping[str, bool],
    proposed: Mapping[str, bool],
) -> bool:
    """Return True when *proposed* strictly improves on *base*.

    The probe is meaningful only when both mappings share an identical,
    non-empty set of mutant identities and every value is a valid bool.
    Blank keys and non-bool values are rejected.

    Args:
        base: Mapping of mutant id to whether the tests killed it (base run).
        proposed: Mapping of mutant id to whether the tests killed it (new run).

    Returns:
        True iff the prerequisites hold, the new kill count strictly
        increases, and the unrounded new kill rate meets
        ``DEFAULT_MIN_SCORE``.

    Raises:
        ValueError: If either mapping contains blank keys or non-bool values.
    """
    _validate(base)
    _validate(proposed)

    if not base:
        raise ValueError("base mapping must be non-empty")
    if not proposed:
        raise ValueError("proposed mapping must be non-empty")

    if set(base) != set(proposed):
        raise ValueError("mutant sets must be identical")

    base_kills = sum(base.values())
    proposed_kills = sum(proposed.values())

    if proposed_kills <= base_kills:
        return False

    rate = proposed_kills / len(proposed)
    return rate >= DEFAULT_MIN_SCORE


def _validate(mapping: Mapping[str, bool]) -> None:
    """Validate that *mapping* has no blank keys and all values are bools.

    Args:
        mapping: The mapping to validate.

    Raises:
        ValueError: If a blank key or non-bool value is found.
    """
    for key, value in mapping.items():
        if not key.strip():
            raise ValueError(f"blank key found: {key!r}")
        if not isinstance(value, bool):
            raise ValueError(f"non-bool value for key {key!r}: {value!r}")


def split_errors(
    rows: Iterable[tuple[str, str, str, tuple[str, ...]]],
) -> list[str]:
    """Validate a plan inventory and return sorted error codes.

    Each row is ``(slice_id, role, task_id, dependencies)``.  A valid plan
    has exactly one ``interface``, one ``tests`` and one ``code`` row per
    slice.  Every task_id must be non-blank and globally unique.  The
    ``tests`` task must directly depend on its slice's ``interface`` task;
    the ``code`` task must directly depend on its slice's ``tests`` task.
    Extra external dependencies are allowed.

    Args:
        rows: Iterable of plan rows to validate.

    Returns:
        A sorted list of unique error codes.  Returns ``[]`` when the plan
        is complete and valid.  Error codes are drawn from:
        ``empty``, ``slice_id``, ``task_id``, ``role``, ``missing``,
        ``dependency``.
    """
    VALID_ROLES = frozenset(("interface", "tests", "code"))
    errors: set[str] = set()

    rows_list = list(rows)
    if not rows_list:
        return ["empty"]

    slice_roles: dict[str, dict[str, _RoleEntry]] = {}
    all_task_ids: dict[str, str] = {}

    for row in rows_list:
        _collect_row(row, VALID_ROLES, errors, slice_roles, all_task_ids)

    _check_missing(slice_roles, errors)
    _check_deps(slice_roles, errors)

    if not errors:
        task_deps: dict[str, tuple[str, ...]] = {}
        for _sid, _role, task_id, deps in rows_list:
            task_deps[task_id] = deps
        ts = graphlib.TopologicalSorter(task_deps)
        try:
            ts.prepare()
        except graphlib.CycleError:
            errors.add("dependency")

    return sorted(errors)


def _collect_row(
    row: tuple[str, str, str, tuple[str, ...]],
    valid_roles: frozenset[str],
    errors: set[str],
    slice_roles: dict[str, dict[str, _RoleEntry]],
    all_task_ids: dict[str, str],
) -> None:
    """Parse one row and record errors for invalid fields."""
    slice_id, role, task_id, deps = row

    if not slice_id.strip():
        errors.add("slice_id")
        return

    if not task_id.strip():
        errors.add("task_id")
        return

    if role not in valid_roles:
        errors.add("role")
        return

    if task_id in all_task_ids:
        errors.add("task_id")
        return
    all_task_ids[task_id] = slice_id

    if slice_id not in slice_roles:
        slice_roles[slice_id] = {}
    if role in slice_roles[slice_id]:
        errors.add("role")
        return

    slice_roles[slice_id][role] = (task_id, deps)


def _check_missing(
    slice_roles: dict[str, dict[str, _RoleEntry]],
    errors: set[str],
) -> None:
    """Add ``missing`` for any slice lacking a required role."""
    for _sid, roles in slice_roles.items():
        for needed in ("interface", "tests", "code"):
            if needed not in roles:
                errors.add("missing")


def _check_deps(
    slice_roles: dict[str, dict[str, _RoleEntry]],
    errors: set[str],
) -> None:
    """Add ``dependency`` for self-deps and wrong cross-deps."""
    for _sid, roles in slice_roles.items():
        for role, (task_id, deps) in roles.items():
            if _bad_dep(task_id, deps, role, roles):
                errors.add("dependency")


def _bad_dep(
    task_id: str,
    deps: tuple[str, ...],
    role: str,
    roles: dict[str, _RoleEntry],
) -> bool:
    """Return True when *task_id* has a dependency problem."""
    if task_id in deps:
        return True
    if role == "tests" and "interface" in roles and roles["interface"][0] not in deps:
        return True
    return bool(role == "code" and "tests" in roles and roles["tests"][0] not in deps)
