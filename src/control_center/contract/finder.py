"""Better models: what the last test run of other models found, per kind of work (spec 8.6, S1).

A run only reports. The model in use changes when the Owner says so, never from here.
"""

from control_center.contract.base import ContractModel


class FinderRow(ContractModel):
    """One kind of work: the model in use beside the one the run would pick.

    Scores are 0 to 1, None when that model wasn't tested in the run. `found` is empty when the run
    has no pick for this work. `better` is true only when `found` is another model with a higher
    score. Speeds are in tokens per second, None when unknown.
    """

    family: str
    current: str
    current_score: float | None
    current_tps: float | None
    found: str
    found_score: float | None
    found_tps: float | None
    better: bool


class FinderRefusal(ContractModel):
    """A model the run refused to test, and why, in the run's own words."""

    name: str
    reasons: list[str]


class ModelFinder(ContractModel):
    """The last run's result.

    `available` is false when there is no readable report; `problem` then says so in plain words.
    `complete` is false when the run stopped early: the tests done so far are kept, but nothing is
    recommended. `started` and `finished` are ISO times.
    """

    available: bool
    problem: str
    started: str | None
    finished: str | None
    complete: bool
    tested: int
    rows: list[FinderRow]
    refused: list[FinderRefusal]
