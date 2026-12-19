"""Compare mutation results for tests-only changes without a vacuous pass.

The ``improves`` function checks whether a proposed mutation report strictly
improves on a base report: same non-empty mutant set, valid boolean kill
values, a strictly higher kill count, and a kill rate meeting the gate
threshold.
"""

from collections.abc import Mapping

from mutate import DEFAULT_MIN_SCORE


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
        if not key:
            raise ValueError(f"blank key found: {key!r}")
        if not isinstance(value, bool):
            raise ValueError(f"non-bool value for key {key!r}: {value!r}")
