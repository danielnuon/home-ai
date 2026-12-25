---
id: wn2-numbers
kind: feature
risk: R2
priority: 5
steps: 20
minutes: 20
data_class: public
depends_on: [wn1-week-rows]
allowed_paths:
  - scripts/local-coder/weekly_numbers.py
  - tests/aiplatform/test_wn2_numbers.py
checks:
  - python -m pytest -q tests/aiplatform/test_wn2_numbers.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn2_numbers.py
  - ruff format --check scripts/local-coder/weekly_numbers.py tests/aiplatform/test_wn2_numbers.py
  - mypy --follow-imports=silent scripts/local-coder/weekly_numbers.py
  - pydoclint scripts/local-coder/weekly_numbers.py
---
# Weekly numbers: the figures and the page

## Goal
Write the bodies of `numbers` and `page` in scripts/local-coder/weekly_numbers.py. The work below is finished and tested: apply it exactly and change nothing else. Never write a file named in the script as a whole.

## Step 1
Save this as /tmp/edit.py and run `python3 /tmp/edit.py` once from the repository's top folder. It prints nothing.
```python
"""Apply the finished edit once."""

from pathlib import Path

EDITS = [
    (
        "scripts/local-coder/weekly_numbers.py",
        r"""import json
import os
import stat
from collections.abc import Mapping, Sequence
from datetime import datetime
""",
        r"""import json
import math
import os
import stat
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
""",
    ),
    (
        "scripts/local-coder/weekly_numbers.py",
        r"""    _ = attempts, samples, closed, end
    _not_written("wn2-numbers")
""",
        r'''    import metrics_report
    import tuning

    start = end - timedelta(days=7)
    week = week_rows(attempts, "time", start, end)
    before = week_rows(attempts, "time", start - timedelta(days=7), start)
    wall = [row["wall_s"] for row in week if _seconds(row.get("wall_s"))]
    ends = [row.get("state") for row in week_rows(closed, "closed", start, end)]
    return {
        "version": 1,
        "end": end.isoformat(),
        "totals": metrics_report.attempt_totals(week),
        "totals_before": metrics_report.attempt_totals(before),
        "wall": metrics_report.wall_summary(wall) if wall else None,
        "occupancy": _occupancy(samples, end),
        "personas": tuning.compare_windows(before, week),
        "heals": dict(sorted(Counter(state for state in ends if isinstance(state, str)).items())),
    }


def _seconds(value: object) -> bool:
    """Whether a value is a length of time."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    return math.isfinite(value) and value >= 0


def _occupancy(samples: Sequence[Mapping[str, Any]], end: datetime) -> dict[str, object] | None:
    """How busy the queue was in the week before ``end``, or None when that isn't known."""
    import metrics_report

    times = [time for time in (_moment(row.get("time")) for row in samples) if time is not None]
    if not times:
        return None
    try:
        return metrics_report.week_report(samples, started=min(times), now=end)
    except ValueError:
        return None
''',
    ),
    (
        "scripts/local-coder/weekly_numbers.py",
        r"""    _ = figures
    _not_written("wn2-numbers")
""",
        r'''    sections = {
        "Attempts": _attempts(figures["totals"], figures["totals_before"]),
        "Time": _time(figures["wall"]),
        "Workers": _workers(figures["occupancy"]),
        "Personas": [_persona(row) for row in figures["personas"]],
        "Repairs of main": [f"{state}: {count}" for state, count in figures["heals"].items()],
    }
    parts = [f"# The week to {figures['end'][:10]}\n"]
    for name, lines in sections.items():
        parts.append(f"## {name}\n\n" + "".join(f"- {line}\n" for line in lines or ["No data yet"]))
    return "\n".join(parts)


def _percent(part: float, whole: float) -> str:
    """A share in whole percent, or a dash when there is nothing to share."""
    return f"{round(100 * part / whole)}%" if whole else "-"


def _beside(now: object, before: object) -> str:
    """A figure with the week before."""
    return f"{now} (before: {before})"


def _attempts(now: Mapping[str, Any], before: Mapping[str, Any]) -> list[str]:
    """The lines about all attempts."""
    if not now["attempts"] and not before["attempts"]:
        return []
    names = {"attempts": "Total", "review": "Built", "failed": "Failed", "infra": "Infrastructure"}
    lines = [f"{name}: {_beside(now[key], before[key])}" for key, name in names.items()]
    built = [_percent(week["review"], week["review"] + week["failed"]) for week in (now, before)]
    return [*lines, f"Share built: {_beside(*built)}"]


def _time(wall: Mapping[str, Any] | None) -> list[str]:
    """The lines about how long an attempt took."""
    if wall is None:
        return []
    names = {"median_s": "Median", "p95_s": "95th percentile"}
    return [f"{name}: {wall[key] / 60:.1f} minutes" for key, name in names.items()]


def _workers(occupancy: Mapping[str, Any] | None) -> list[str]:
    """The lines about how much work waited."""
    if occupancy is None or not occupancy["active"]:
        return []
    waited = _percent(occupancy["busy"], occupancy["active"])
    measured = "yes" if occupancy["complete"] else "no"
    return [f"Work waited for more workers: {waited} of the time", f"Whole week: {measured}"]


def _persona(row: Mapping[str, Any]) -> str:
    """The line about one persona."""
    name = "no persona" if row["persona"] == "unspecified" else row["persona"]
    attempts, share, tokens = (
        [row[f"{week}_{key}"] for week in ("after", "before")]
        for key in ("attempts", "pass_pct", "tokens")
    )
    built = _beside(*("-" if value is None else f"{round(value)}%" for value in share))
    used = _beside(*("-" if value is None else value for value in tokens))
    return f"{name}: {_beside(*attempts)} attempts, {built} built, {used} tokens"
''',
    ),
]
for name, old, new in EDITS:
    path = Path(name)
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, name
    path.write_text(text.replace(old, new), encoding="utf-8")
```

## Step 2
Write tests/aiplatform/test_wn2_numbers.py with this text.
```python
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
```

## Step 3
Run the checks above. If one fails, compare your file with the text here first; a copying slip is the likely cause.

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit a pin test. This touches a protected path: an independent reviewer reads every line.

## Done when
Every check above passes in /work. Then submit.
