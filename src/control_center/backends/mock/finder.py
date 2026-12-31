"""A made-up test run of other models, for development and tests."""

from control_center.contract.finder import FinderRefusal, FinderRow, ModelFinder


def _row(family: str, now: tuple[str, float, float], found: tuple[str, float, float]) -> FinderRow:
    """One row from (name, score, speed) of the model in use and the one found."""
    return FinderRow(
        family=family,
        current=now[0],
        current_score=now[1],
        current_tps=now[2],
        found=found[0],
        found_score=found[1],
        found_tps=found[2],
        better=found[0] != now[0] and found[1] > now[1],
    )


class MockFinder:
    """One finished run: two better models, one to keep and two refused."""

    def latest(self) -> ModelFinder:
        """The canned run."""
        return ModelFinder(
            available=True,
            problem="",
            started="2026-12-20T10:10:00+00:00",
            finished="2026-12-20T12:40:00+00:00",
            complete=True,
            tested=4,
            rows=[
                _row("CODE", ("Resident 35B", 0.64, 64.0), ("Sample Flash", 0.70, 58.0)),
                _row("REVIEW", ("Reviewer 27B", 0.79, 41.0), ("Sample 26B", 0.83, 44.0)),
                _row("CONVERSE", ("Resident 35B", 0.81, 64.0), ("Resident 35B", 0.81, 64.0)),
            ],
            refused=[
                FinderRefusal(name="Sample 90B", reasons=["too large for this Mac"]),
                FinderRefusal(name="Sample 12B", reasons=["a file differs from the maker's copy"]),
            ],
        )
