"""Tests for the id and the blank lines of a frontier review file."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))
import local_review as lr


@pytest.mark.parametrize("bad", [5, None, ["a"]])
def test_an_id_that_is_not_text_is_refused(bad: object) -> None:
    """A number, null or a list as id is a bad id and gives no record."""
    line = json.dumps({"id": bad, "verdict": "fix"})
    assert lr.frontier_records(line) == ({}, ["line 1: bad id"])


def test_a_line_without_an_id_is_refused() -> None:
    """A line without an id is a bad id."""
    assert lr.frontier_records('{"verdict": "fix"}') == ({}, ["line 1: bad id"])


@pytest.mark.parametrize("blank", ["   ", "\r", "\t"])
def test_a_line_of_spaces_is_blank(blank: str) -> None:
    """A line of only white space is skipped, and still counted."""
    assert lr.frontier_records(blank) == ({}, [])
    assert lr.frontier_records(blank + "\n\nnot json") == ({}, ["line 3: not JSON"])


def test_rates_count_out_of_total() -> None:
    """Each rate is the count first and the total second."""
    outcomes = ["catch", "miss", "miss", "false_alarm", "agree", "agree", "agree", "no_local"]
    assert lr.rates(outcomes) == {"caught": (1, 3), "false_alarms": (1, 4)}
