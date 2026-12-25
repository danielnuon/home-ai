"""Weekly numbers: the figures and the page (wn2)."""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

LOCAL_CODER = Path(__file__).resolve().parents[2] / "scripts" / "local-coder"
sys.path.insert(0, str(LOCAL_CODER))
import weekly_numbers  # noqa: E402

END = datetime(2026, 1, 12, tzinfo=UTC)
DAY = timedelta(days=1)


def attempt(ago: timedelta, result: str = "review", **more: Any) -> dict[str, Any]:
    """One attempt that long before the end of the week."""
    row = {"time": (END - ago).isoformat(), "result": result, "wall_s": 120, "persona": "coder"}
    return row | {"tokens_in": 10, "tokens_out": 5} | more


def sample(ago: timedelta, eligible: int = 0) -> dict[str, Any]:
    """One minute of the queue."""
    counts = {"running": 2, "ready": 4, "eligible": eligible}
    return {"time": (END - ago).isoformat()} | counts


ATTEMPTS = [
    attempt(20 * DAY),
    *(attempt(8 * DAY, result) for result in ("review", "failed")),
    attempt(7 * DAY),
    attempt(2 * DAY, wall_s=600),
    attempt(DAY, "failed", persona=None, tokens_in=None),
    attempt(DAY, "infra", wall_s=0),
    attempt(timedelta(0)),
]
CLOSED = [
    {"closed": (END - ago).isoformat(), "state": state}
    for ago, state in [(DAY, "healed"), (DAY, "flaky"), (3 * DAY, "healed"), (9 * DAY, "parked")]
]
CLOSED.append({"closed": (END - DAY).isoformat(), "state": ["odd"]})
EMPTY = weekly_numbers.numbers([], [], [], END)


def test_each_week_has_its_own_attempts() -> None:
    """Older rows and the first moment of the next week count nowhere."""
    figures = weekly_numbers.numbers(ATTEMPTS, [], [], END)
    assert (figures["version"], figures["end"]) == (1, "2026-01-12T00:00:00+00:00")
    found = [
        {key: figures[name][key] for key in ("attempts", "review", "failed", "infra")}
        for name in ("totals", "totals_before")
    ]
    assert found == [
        {"attempts": 4, "review": 2, "failed": 1, "infra": 1},
        {"attempts": 2, "review": 1, "failed": 1, "infra": 0},
    ]
    assert figures["wall"]["samples"] == 4
    assert figures["wall"]["max_s"] == 600
    coder = next(row for row in figures["personas"] if row["persona"] == "coder")
    assert (coder["before_attempts"], coder["after_attempts"]) == (2, 3)


@pytest.mark.parametrize("wall", [None, -1, True, float("nan"), float("inf"), "3"])
def test_a_time_that_is_none(wall: object) -> None:
    """It is left out, and the good ones still count."""
    odd = attempt(DAY, wall_s=wall)
    assert weekly_numbers.numbers([odd], [], [], END)["wall"] is None
    assert weekly_numbers.numbers([odd, attempt(DAY)], [], [], END)["wall"]["samples"] == 1


def test_how_busy_the_queue_was() -> None:
    """Whether the week is whole depends on the oldest sample, wherever it stands."""
    late = [sample(DAY, 3), sample(2 * DAY)]
    found = weekly_numbers.numbers([], late, [], END)["occupancy"]
    assert (found["active"], found["busy"], found["complete"]) == (2, 1, False)
    whole = [*late, {"time": "soon"}, sample(7 * DAY)]
    found = weekly_numbers.numbers([], whole, [], END)["occupancy"]
    assert (found["active"], found["complete"]) == (3, True)


@pytest.mark.parametrize("samples", [[], [{}, {"time": "soon"}], [sample(-DAY)]])
def test_no_samples_yet(samples: list[dict[str, Any]]) -> None:
    """None, none with a time, or only later ones."""
    assert weekly_numbers.numbers([], samples, [], END)["occupancy"] is None


def test_the_repairs_of_the_week() -> None:
    """Counted by how they ended, in the order of the words."""
    heals = weekly_numbers.numbers([], [], CLOSED, END)["heals"]
    assert list(heals.items()) == [("flaky", 1), ("healed", 2)]


def test_the_page() -> None:
    """Every figure with its unit and the week before."""
    figures = weekly_numbers.numbers(ATTEMPTS, [sample(DAY, 3), sample(2 * DAY)], CLOSED, END)
    json.dumps(figures, allow_nan=False)
    assert weekly_numbers.page(figures) == (
        "# The week to 2026-01-12\n"
        "\n## Attempts\n\n"
        "- Total: 4 (before: 2)\n"
        "- Built: 2 (before: 1)\n"
        "- Failed: 1 (before: 1)\n"
        "- Infrastructure: 1 (before: 0)\n"
        "- Share built: 67% (before: 50%)\n"
        "\n## Time\n\n"
        "- Median: 2.0 minutes\n"
        "- 95th percentile: 10.0 minutes\n"
        "\n## Workers\n\n"
        "- Work waited for more workers: 50% of the time\n"
        "- Whole week: no\n"
        "\n## Personas\n\n"
        "- coder: 3 (before: 2) attempts, 100% (before: 50%) built, 45 (before: 30) tokens\n"
        "- no persona: 1 (before: 0) attempts, 0% (before: -) built, - (before: -) tokens\n"
        "\n## Repairs of main\n\n"
        "- flaky: 1\n"
        "- healed: 2\n"
    )


def test_the_page_of_an_empty_week() -> None:
    """Every section is there and says so."""
    json.dumps(EMPTY, allow_nan=False)
    names = ("Attempts", "Time", "Workers", "Personas", "Repairs of main")
    sections = "".join(f"\n## {name}\n\n- No data yet\n" for name in names)
    assert weekly_numbers.page(EMPTY) == "# The week to 2026-01-12\n" + sections


def test_a_queue_that_only_rested() -> None:
    """No active minute is no data; a week with only outside faults has no share."""
    idle = sample(8 * DAY) | {"running": 0, "ready": 0}
    figures = weekly_numbers.numbers([attempt(DAY, "infra")], [idle], [], END)
    text = weekly_numbers.page(figures)
    assert "## Workers\n\n- No data yet\n" in text
    assert "- Share built: - (before: -)\n" in text


def test_a_week_without_attempts_after_one_with() -> None:
    """A stop is worth showing."""
    text = weekly_numbers.page(weekly_numbers.numbers([attempt(8 * DAY)], [], [], END))
    assert "- Total: 0 (before: 1)\n" in text
