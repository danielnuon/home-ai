"""Tests that within_budget rejects wrong types before trying a tokenizer."""

from unittest.mock import Mock

import pytest

from tests.aiplatform.test_pb1_prompt_budget import prompt_budget


@pytest.mark.parametrize(
    "spec",
    [b"bytes", 42, True, ["text"], None],
)
def test_within_budget_rejects_wrong_spec_types(spec):
    """Require ValueError and counter.assert_not_called() for wrong spec types."""
    counter = Mock(return_value=1)
    with pytest.raises(ValueError):
        prompt_budget.within_budget(spec, [], 1000, counter)
    counter.assert_not_called()


def test_within_budget_negative_count_in_excerpt_not_hidden():
    """A later invalid negative count in an excerpt must raise ValueError."""
    spec = "valid spec text"
    counts = [100, 200, -1]
    counter = Mock(side_effect=counts)
    with pytest.raises(ValueError):
        prompt_budget.within_budget(spec, ["excerpt1", "excerpt2", "excerpt3"], 1000, counter)
    assert counter.call_count == 3
