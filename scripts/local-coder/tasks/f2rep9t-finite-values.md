---
id: f2rep9t-finite-values
kind: tests
risk: R2
priority: 2
steps: 20
minutes: 20
data_class: public
depends_on: [f2rep6-strict-input-f1]
allowed_paths:
  - tests/aiplatform/test_f2rep9t_finite_values.py
checks:
  - python -m pytest -q tests/aiplatform/test_f2rep9t_finite_values.py
  - ruff check tests/aiplatform/test_f2rep9t_finite_values.py
  - ruff format --check tests/aiplatform/test_f2rep9t_finite_values.py
---
# Test what the comparison report counts as a finite number

## Goal
The fix of f2rep6 left out the test that its review asked for, so the mutation score stays under 0.80.

## Step 1
Create `tests/aiplatform/test_f2rep9t_finite_values.py` with exactly this text:

```python
"""What the comparison report counts as a finite number."""

import importlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/local-coder"))
report = importlib.import_module("comparison_report")


@pytest.mark.parametrize("value", [True, False, "1", None, float("nan"), float("inf"), 10**400])
def test_these_are_not_finite_numbers(value: object) -> None:
    """A flag, text, nothing, NaN, infinity and a number no float can hold are refused."""
    assert report._is_finite_value(value) is False


@pytest.mark.parametrize("value", [0, 1.5, -3])
def test_these_are_finite_numbers(value: object) -> None:
    """Ordinary numbers count."""
    assert report._is_finite_value(value) is True
```

## Boundaries
Only the listed path. Change nothing else. No network, no new packages.

## Done when
Every check passes. Then submit.
