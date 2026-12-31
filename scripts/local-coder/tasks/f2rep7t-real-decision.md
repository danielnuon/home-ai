---
id: f2rep7t-real-decision
kind: tests
risk: R2
priority: 2
steps: 25
minutes: 25
data_class: public
depends_on: [f2rep4t-report-decision]
allowed_paths:
  - tests/aiplatform/test_f2rep4t_report_decision.py
checks:
  - python -m pytest -q tests/aiplatform/test_f2rep4t_report_decision.py
  - ruff check tests/aiplatform/test_f2rep4t_report_decision.py
  - ruff format --check tests/aiplatform/test_f2rep4t_report_decision.py
---
# Test the decision at twice the model time for real

## Goal
The old test raised the lean time too, so it never reached the point it was written for, and no test expected `keep_lifecycle` to be false. This version checks exactly twice, one millisecond more, and one finding fewer in either arm.

## Step 1
Replace or create `tests/aiplatform/test_f2rep4t_report_decision.py` with exactly this text, without its first line (`# FILE ...`):

```python
# FILE tests/aiplatform/test_f2rep4t_report_decision.py
"""The comparison's decision at exactly twice the model time, through the real scoring code."""

import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
comparison = importlib.import_module("comparison")
comparison_input = importlib.import_module("comparison_input")
report = importlib.import_module("comparison_report")

SEED = 7
SLICES = [f"slice-{n:02d}" for n in range(20)]
ARMS = comparison.assign_arms(SLICES, SEED)
LIFECYCLE = [name for name in SLICES if ARMS[name] == "lifecycle"]


def _row(name: str, attempt: int, seconds: float) -> dict[str, Any]:
    """One attempt that spent *seconds* of model time."""
    return {
        "id": f"task-{name}",
        "attempt": attempt,
        "prefill_ms": 0.0,
        "decode_ms": seconds * 1000,
        "wall_s": seconds,
    }


def _summary(*, extra_attempt: bool = False, fewer_in: str | None = None) -> dict[str, Any]:
    """Score one second per lean slice and two per lifecycle slice, one blocking finding each.

    *extra_attempt* puts a failed attempt of one millisecond before a lifecycle slice's last one.
    *fewer_in* is a slice without its blocking finding.
    """
    attempts = {f"task-{name}": 1 for name in SLICES}
    rows = [_row(name, 1, 2.0 if name in LIFECYCLE else 1.0) for name in SLICES]
    if extra_attempt:
        first = LIFECYCLE[0]
        attempts[f"task-{first}"] = 2
        rows = [row for row in rows if row["id"] != f"task-{first}"]
        rows += [_row(first, 1, 0.001), _row(first, 2, 2.0)]
    findings = {
        case: {"blocking": int(name != fewer_in), "fixes": 0, "survived": 0}
        for case, name in comparison_input.audit_keys(SLICES, SEED).items()
    }
    data = {
        "version": 1,
        "seed": SEED,
        "groups": {name: [f"task-{name}"] for name in SLICES},
        "attempts": attempts,
        "rows": rows,
        "findings": findings,
    }
    result: dict[str, Any] = report.summarize(json.dumps(data))
    return result


def _figures(result: dict[str, Any], field: str) -> tuple[float, float]:
    """One figure of the lean arm and of the lifecycle arm."""
    return result["lean"][field], result["lifecycle"][field]


def test_exactly_twice_the_time_keeps_the_lifecycle() -> None:
    """Equal findings at exactly twice the time is not more than twice."""
    result = _summary()
    assert _figures(result, "blocking") == (10, 10)
    assert _figures(result, "model_s") == (10.0, 20.0)
    assert result["keep_lifecycle"] is True


def test_a_failed_attempt_of_a_millisecond_tips_the_decision() -> None:
    """A failed attempt counts, so the time is just over twice and the lifecycle is dropped."""
    result = _summary(extra_attempt=True)
    assert _figures(result, "blocking") == (10, 10)
    assert _figures(result, "model_s") == pytest.approx((10.0, 20.001), abs=1e-9)
    assert result["keep_lifecycle"] is False


def test_one_finding_fewer_keeps_the_lifecycle_at_any_price() -> None:
    """The same time, but one blocking finding fewer in a lifecycle slice."""
    result = _summary(extra_attempt=True, fewer_in=LIFECYCLE[3])
    assert _figures(result, "blocking") == (10, 9)
    assert result["keep_lifecycle"] is True


def test_one_finding_fewer_in_a_lean_slice_drops_it() -> None:
    """The blinded case leads back to the right arm."""
    lean = next(name for name in SLICES if name not in LIFECYCLE)
    result = _summary(extra_attempt=True, fewer_in=lean)
    assert _figures(result, "blocking") == (9, 10)
    assert result["keep_lifecycle"] is False


def test_the_report_holds_only_totals() -> None:
    """No slice, task, case or seed appears in it."""
    result = _summary()
    fields = {"blocking", "fixes", "survived", "model_s", "wall_s"}
    assert set(result) == {"lean", "lifecycle", "keep_lifecycle"}
    assert set(result["lean"]) == set(result["lifecycle"]) == fields
```

## Read only these
- `sed -n 1,20p tests/aiplatform/test_f2rep4t_report_decision.py`

## Boundaries
Only the listed paths. Change nothing beyond the steps. No network, no new packages, only made-up values.

## Done when
All checks pass.
