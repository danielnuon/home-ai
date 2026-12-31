"""A damaged repair history is refused without repeating what it holds."""

import sys
import traceback
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import repair_path

BAD = [
    [("marker-root", "", "split")],
    [("marker-root", "a", "marker-kind")],
    [("marker-root", "a", "split"), ("marker-other", "a", "split")],
    [("marker-root", "a")],
    [(7, "marker-action", "split")],
    [None],
]


@pytest.mark.parametrize("events", BAD)
def test_a_bad_history_gives_one_plain_error(events: list[object]) -> None:
    """Every damaged shape is a ValueError whose printed text names no event."""
    with pytest.raises(ValueError, match=r"^the repair history is not valid$") as caught:
        repair_path.proposal("task-1", "steps", second_failure=False, events=iter(events))
    shown = "".join(traceback.format_exception_only(caught.value))
    assert "marker" not in shown
    assert caught.value.__suppress_context__
