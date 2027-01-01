"""The wording and exit code of the planner replay's result."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import replay_report
from replay_report import Outcome

FIRST = Outcome(True, True, 4, 4)
LATER = Outcome(True, False, 3, 4)
INVALID = Outcome(False, True, 4, 4)
# The id and the old task's name differ, as in the real file.
CASES: list[dict[str, Any]] = [
    {"id": f"replay-{n}", "past": f"old-{n}", "reference_first_pass": True} for n in range(10)
]


def _found(*changed: Outcome | None) -> dict[str, Outcome | None]:
    """Ten outcomes at the first try, with the first ones changed."""
    outcomes = [*changed, *[FIRST] * (10 - len(changed))]
    return {f"replay-{n}": one for n, one in enumerate(outcomes)}


@pytest.mark.parametrize(
    ("found", "code"),
    [
        (_found(), 0),
        (_found(LATER, LATER), 0),
        (_found(LATER, LATER, LATER), 1),
        (_found(INVALID), 1),
    ],
)
def test_the_bar_is_eight_first_tries_and_ten_valid_plans(
    found: dict[str, Outcome | None], code: int
) -> None:
    """Eight of ten is enough, seven isn't, and one invalid plan fails the run."""
    assert replay_report.report(CASES, found)[1] == code


def test_an_unfinished_run_never_says_passed_or_failed() -> None:
    """It counts the items that ended, for an outcome that is None and for one that is missing."""
    missing = _found()
    del missing["replay-4"]
    for found in (_found(None), missing):
        text, code = replay_report.report(CASES, found)
        assert (text, code) == ("Not finished: 9 of 10 items have ended.", 2)
    assert replay_report.report(CASES, {}) == ("Not finished: 0 of 10 items have ended.", 2)


def test_the_whole_text_names_each_item_once() -> None:
    """One invalid plan, one later try and eight first tries."""
    text, code = replay_report.report(CASES, _found(INVALID, LATER))
    assert code == 1
    assert text.split("\n") == [
        "Not passed.",
        "Valid plans: 9 of 10.",
        "Passed at the first try: 8 items; the old specs: 10. The bar is 80%: 8 items.",
        "Both sides count checks passed at attempt 1; faults found in review count on neither.",
        "Tasks that passed at the first try: 39 of 40.",
        "replay-0: no valid plan",
        "replay-1: needed more tries or got stuck",
        *[f"replay-{n}: first try" for n in range(2, 10)],
    ]


def test_no_old_first_pass_is_a_result_not_a_crash() -> None:
    """Without one old first pass the run can't pass, and the text still comes."""
    cases = [case | {"reference_first_pass": False} for case in CASES]
    text, code = replay_report.report(cases, _found())
    assert code == 1
    assert "the old specs: 0. The bar is 80%: 0 items." in text
