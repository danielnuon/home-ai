---
id: rj2-review-outcome
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [rj1-review-spec]
allowed_paths:
  - scripts/local-coder/review_job.py
  - tests/aiplatform/test_factory_review_outcome.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_review_outcome.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/review_job.py tests/aiplatform/test_factory_review_outcome.py
  - ruff format --check scripts/local-coder/review_job.py tests/aiplatform/test_factory_review_outcome.py
---
# Review job: write `outcome`

## Goal
Write the bodies of `outcome` in `scripts/local-coder/review_job.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. Leave `rework_spec` as it is.
Create `tests/aiplatform/test_factory_review_outcome.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/review_job.py` (constants).
- `sed -n '/^def outcome(/,/^def rework_spec(/p' scripts/local-coder/review_job.py` (the functions you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Build verdicts with `verdict.py`'s dataclasses, loaded by path like this module (`scripts/local-coder/verdict.py`).
## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "review_job.py"
_SPEC = importlib.util.spec_from_file_location("review_job_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
rj = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = rj
_SPEC.loader.exec_module(rj)
```

## Tests to write
1. `outcome(None, 0, "bad json", 0)` -> `{"action": "retry_review", "note": "verdict unreadable: bad json"}`.
2. `approve` with 2 minor findings, 0 probe failures -> `approve`, note `"approved with 2 minor findings"`.
3. `approve`, no findings, 1 probe failure, rounds 0 -> `rework`, note `"0 blocking findings, 1 probe failures"`.
4. `changes` with 1 blocking finding, rounds 1 -> `rework`; rounds 2 -> `park` with note `"still blocked after 2 rounds"`.
5. `changes` with only minor findings -> blocking (verdict is changes) -> `rework` at rounds 0.

## Done when
Every command under `checks` passes.
