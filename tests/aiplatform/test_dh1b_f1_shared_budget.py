"""Two split halves share one repair budget, and a contradictory history is refused."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
repair_chain = importlib.import_module("repair_chain")

HALVES = [("half-a", "root"), ("half-b", "root")]
SPENT = [("root", "split-1", "split"), ("half-a", "repair-1", "repair_spec")]


@pytest.mark.parametrize(
    ("cause", "expected"),
    [
        ("steps", "park"),
        ("spec_error", "park"),
        ("overflow", "park"),
        ("check_failed", "park"),
        ("infra", "backoff"),
    ],
)
def test_split_and_one_repair_spend_the_siblings_budget(cause: str, expected: str) -> None:
    """The other half parks on its first failure; only trouble with the machine waits."""
    # Iterators, because a caller may stream both and each can be read only once.
    found = repair_chain.family_action("half-b", cause, False, iter(HALVES), iter(SPENT))
    assert found == expected


def test_a_split_alone_leaves_one_repair() -> None:
    """After only the split, the other half may still be repaired once."""
    found = repair_chain.family_action("half-b", "spec_error", False, HALVES, SPENT[:1])
    assert found == "repair_spec"


def test_one_action_with_two_kinds_is_refused_across_halves() -> None:
    """The same action can't be free for one half and a repair for the other."""
    actions = [("half-a", "same-1", "retry"), ("half-b", "same-1", "repair_spec")]
    with pytest.raises(ValueError, match=r"^invalid repair history$"):
        repair_chain.family_action("half-b", "steps", False, HALVES, actions)
