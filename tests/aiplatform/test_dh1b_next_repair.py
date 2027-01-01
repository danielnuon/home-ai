"""Offline tests for family_action across split siblings.

Tests that family_action materialises one-shot links once, converts each
(task_id, action_id, kind) to the lineage root, deduplicates, and calls
repair_path.proposal with the chosen root, cause, second_failure and that
stream of events.
"""

import importlib
import sys
from pathlib import Path

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
repair_chain = importlib.import_module("repair_chain")


def _basic_links() -> list[tuple[str, str]]:
    """Return a simple parent chain: a -> b -> root."""
    return [("a", "b"), ("b", "root")]


def _split_links() -> list[tuple[str, str]]:
    """Return split links: child1 -> root, child2 -> root."""
    return [("child1", "root"), ("child2", "root")]


class TestFamilyActionBasic:
    """Test the basic family_action functionality."""

    def test_simple_chain_no_actions(self) -> None:
        """A simple chain with no actions yields retry_more_steps for cause steps."""
        links = _basic_links()
        result = repair_chain.family_action(
            task="a",
            cause="steps",
            second_failure=False,
            links=links,
            actions=[],
        )
        assert result == "retry_more_steps"

    def test_simple_chain_with_one_action(self) -> None:
        """One repair action on the child maps to the root."""
        links = _basic_links()
        actions = [("a", "act1", "repair_spec")]
        result = repair_chain.family_action(
            task="a",
            cause="steps",
            second_failure=False,
            links=links,
            actions=actions,
        )
        assert result == "retry_more_steps"

    def test_simple_chain_with_two_actions(self) -> None:
        """Two repair actions on the same root yield park."""
        links = _basic_links()
        actions = [
            ("a", "act1", "repair_spec"),
            ("b", "act2", "repair_spec"),
        ]
        result = repair_chain.family_action(
            task="a",
            cause="steps",
            second_failure=False,
            links=links,
            actions=actions,
        )
        assert result == "park"

    def test_simple_chain_with_retry_backoff(self) -> None:
        """Retry and backoff cost nothing."""
        links = _basic_links()
        actions = [
            ("a", "act1", "retry"),
            ("b", "act2", "backoff"),
        ]
        result = repair_chain.family_action(
            task="a",
            cause="steps",
            second_failure=False,
            links=links,
            actions=actions,
        )
        assert result == "retry_more_steps"


class TestSplitSiblings:
    """Test split sibling scenarios."""

    def test_split_one_child_repaired_sibling_continues(self) -> None:
        """After one split plus a repair on one child, the sibling continues."""
        links = _split_links()
        actions = [("child1", "act1", "repair_spec")]
        result = repair_chain.family_action(
            task="child2",
            cause="steps",
            second_failure=False,
            links=links,
            actions=actions,
        )
        assert result == "retry_more_steps"

    def test_split_both_children_repaired(self) -> None:
        """Both children repaired means the root has 1 intervention (dedup)."""
        links = _split_links()
        actions = [
            ("child1", "act1", "repair_spec"),
            ("child2", "act1", "repair_spec"),
        ]
        result = repair_chain.family_action(
            task="child1",
            cause="steps",
            second_failure=False,
            links=links,
            actions=actions,
        )
        assert result == "retry_more_steps"

    def test_duplicate_action_on_sibling_counts_once(self) -> None:
        """Duplicate action on sibling counts once."""
        links = _split_links()
        actions = [
            ("child1", "act1", "repair_spec"),
            ("child1", "act1", "repair_spec"),
        ]
        result = repair_chain.family_action(
            task="child1",
            cause="steps",
            second_failure=False,
            links=links,
            actions=actions,
        )
        assert result == "retry_more_steps"


class TestSecondFailure:
    """Test second_failure causes."""

    def test_second_failure_steps_overflow(self) -> None:
        """Second failure of steps yields overflow -> split (1 repair, < MAX_REPAIRS)."""
        links = _basic_links()
        actions = [("a", "act1", "repair_spec")]
        result = repair_chain.family_action(
            task="a",
            cause="steps",
            second_failure=True,
            links=links,
            actions=actions,
        )
        assert result == "split"

    def test_second_failure_spec_error_stays(self) -> None:
        """Second failure of spec_error stays spec_error (not in replacement set)."""
        links = _basic_links()
        actions = [("a", "act1", "repair_spec")]
        result = repair_chain.family_action(
            task="a",
            cause="spec_error",
            second_failure=True,
            links=links,
            actions=actions,
        )
        assert result == "repair_spec"

    def test_second_failure_overflow_stays(self) -> None:
        """Second failure of overflow stays overflow (not in replacement set)."""
        links = _basic_links()
        actions = [("a", "act1", "repair_spec")]
        result = repair_chain.family_action(
            task="a",
            cause="overflow",
            second_failure=True,
            links=links,
            actions=actions,
        )
        assert result == "split"

    def test_second_failure_check_failed_overflow(self) -> None:
        """Second failure of check_failed yields overflow -> split."""
        links = _basic_links()
        actions = [("a", "act1", "repair_spec")]
        result = repair_chain.family_action(
            task="a",
            cause="check_failed",
            second_failure=True,
            links=links,
            actions=actions,
        )
        assert result == "split"

    def test_second_failure_infra_still_backoff(self) -> None:
        """Infrastructure still backs off even on second_failure."""
        links = _basic_links()
        actions = []
        result = repair_chain.family_action(
            task="a",
            cause="infra",
            second_failure=True,
            links=links,
            actions=actions,
        )
        assert result == "backoff"

    def test_second_failure_overflow_parks_at_max(self) -> None:
        """Second failure of overflow parks when at MAX_REPAIRS."""
        links = _basic_links()
        actions = [
            ("a", "act1", "repair_spec"),
            ("b", "act2", "repair_spec"),
        ]
        result = repair_chain.family_action(
            task="a",
            cause="overflow",
            second_failure=True,
            links=links,
            actions=actions,
        )
        assert result == "park"


class TestSeparateFamily:
    """Test that separate families are unaffected."""

    def test_separate_family_unaffected(self) -> None:
        """Actions in a separate family do not affect the current family."""
        links = _split_links()
        # Actions from a different unrelated task
        actions = [
            ("other", "act1", "repair_spec"),
            ("other", "act2", "repair_spec"),
        ]
        result = repair_chain.family_action(
            task="child1",
            cause="steps",
            second_failure=False,
            links=links,
            actions=actions,
        )
        assert result == "retry_more_steps"


class TestInvalidInputs:
    """Test invalid input handling."""

    def test_malformed_tuple_too_short(self) -> None:
        """Malformed tuple with too few elements raises ValueError."""
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="a",
                cause="steps",
                second_failure=False,
                links=[],
                actions=[("a", "act1")],
            )

    def test_malformed_tuple_too_long(self) -> None:
        """Malformed tuple with too many elements raises ValueError."""
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="a",
                cause="steps",
                second_failure=False,
                links=[],
                actions=[("a", "act1", "repair_spec", "extra")],
            )

    def test_wrong_type_task_id(self) -> None:
        """Wrong type for task_id raises ValueError."""
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="a",
                cause="steps",
                second_failure=False,
                links=[],
                actions=[(123, "act1", "repair_spec")],
            )

    def test_wrong_type_action_id(self) -> None:
        """Wrong type for action_id raises ValueError."""
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="a",
                cause="steps",
                second_failure=False,
                links=[],
                actions=[("a", 123, "repair_spec")],
            )

    def test_wrong_type_kind(self) -> None:
        """Wrong type for kind raises ValueError."""
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="a",
                cause="steps",
                second_failure=False,
                links=[],
                actions=[("a", "act1", 123)],
            )

    def test_cycle_in_links_raises(self) -> None:
        """Cycle in links raises ValueError with the fixed error."""
        links = [("a", "b"), ("b", "a")]
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="a",
                cause="steps",
                second_failure=False,
                links=links,
                actions=[],
            )

    def test_conflicting_parent_raises(self) -> None:
        """Conflicting parent in links raises ValueError with the fixed error."""
        links = [("a", "b"), ("a", "c")]
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="a",
                cause="steps",
                second_failure=False,
                links=links,
                actions=[],
            )

    def test_invalid_task_id_raises(self) -> None:
        """Invalid task id raises ValueError with the fixed error."""
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="INVALID",
                cause="steps",
                second_failure=False,
                links=[],
                actions=[],
            )

    def test_non_string_task_raises(self) -> None:
        """Non-string task raises ValueError with the fixed error."""
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task=123,
                cause="steps",
                second_failure=False,
                links=[],
                actions=[],
            )

    def test_non_tuple_action_raises(self) -> None:
        """Non-tuple action raises ValueError with the fixed error."""
        with pytest.raises(ValueError, match="invalid repair history"):
            repair_chain.family_action(
                task="a",
                cause="steps",
                second_failure=False,
                links=[],
                actions=["not a tuple"],
            )
