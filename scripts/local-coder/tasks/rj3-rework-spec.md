---
id: rj3-rework-spec
kind: feature
priority: 30
steps: 70
minutes: 40
data_class: public
depends_on: [rj2-review-outcome]
allowed_paths:
  - scripts/local-coder/review_job.py
  - tests/aiplatform/test_factory_rework_spec.py
checks:
  - python -m pytest -q tests/aiplatform/test_factory_rework_spec.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/review_job.py tests/aiplatform/test_factory_rework_spec.py
  - ruff format --check scripts/local-coder/review_job.py tests/aiplatform/test_factory_rework_spec.py
---
# Review job: write `rework_spec`

## Goal
Write the bodies of `rework_spec` in `scripts/local-coder/review_job.py` exactly as their docstrings say.
This is the dev factory's own quality gate (spec v2 9.3, decision 259): it decides what merges
without Claude, so follow the docstrings to the letter. This task writes the last body in the file, so also delete the `_not_written` function and the `NoReturn` import.
Create `tests/aiplatform/test_factory_rework_spec.py` with the tests below.

## Read only these
- `sed -n '1,/^def _not_written/p' scripts/local-coder/review_job.py` (constants).
- `sed -n '/^def rework_spec(/,$p' scripts/local-coder/review_job.py` (the function you write).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Edit the front matter line by line; don't re-serialize it, so other keys stay byte-identical.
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
Use a small spec text with `id: abc`, `allowed_paths:` and a body.
1. Id becomes `abc-rw1` and a `replaces: [abc]` line follows the id line; other front matter lines unchanged.
2. A spec with `id: abc-rw1` and `replaces: [abc]` becomes `abc-rw2` with `replaces: [abc-rw1]` (one replaces line only).
3. A 64-char id still gives a valid id of at most 64 chars ending `-rw1`.
4. Findings appear as `- src/a.py:3 (blocking): why` bullets in order under `## Review findings to fix`.
5. Probe failures add `## Probe tests that failed`; with none, that heading is absent.
6. A text without front matter, or without `id:`, raises `ValueError`.
7. Output parses with `task_queue.parse_front` and ends with one newline.

## Done when
Every command under `checks` passes.
