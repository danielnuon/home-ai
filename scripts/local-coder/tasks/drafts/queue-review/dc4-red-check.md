---
id: dc4-red-check
kind: feature
risk: R2
priority: 30
steps: 60
minutes: 35
data_class: public
gates: [queue-fix-merged, done:dc4-red-check, done:vd2-probe-module, done:rj3-rework-spec, done:mu4-main]
allowed_paths:
  - config/factory/protected_paths.txt
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_queue_protected_paths.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_protected_paths.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_protected_paths.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_protected_paths.py
---
# Protected paths list and `JOBS` review entry

## Goal
Write `config/factory/protected_paths.txt` from spec v2 9.3.3 and add `"review"` to `JOBS` in
`scripts/local-coder/task_queue.py`. This is the factory's own quality gate (spec v2 9.3.3):
it decides what merges without Claude, so follow the spec to the letter.

## Read only these
- `sed -n '/^#### 9.3.3/,/^#### 9.3.4/p' docs/spec/build-spec-v2.md | head -c 3000` (the protected paths list).
- `sed -n '/^JOBS = /,/^DATA_CLASSES/p' scripts/local-coder/task_queue.py` (the JOBS constant).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- The protected paths file has one path pattern per line, no comments, no blank lines, ending
  with one newline.
- `JOBS` must include `"review"` alongside the existing entries.

## Writing `protected_paths.txt`
Create `config/factory/protected_paths.txt` with exactly these lines (one per line, no trailing
whitespace, ending with one newline):
```
approval gate
tool server
policy engine
secrets broker
audit logger
egress proxy
Docker API proxy
mount wrapper
isolation
aivault
scrubber
burst adapter
persona grants
release applier
Control Center auth
scripts/local-coder/
integrator
validator
.github/
Makefile
policy.yaml
personas/
docs/quality/seeded-defects/
```

## Tests to write
Build the test file `tests/aiplatform/test_queue_protected_paths.py`. 1. `protected_paths.txt`
exists and has exactly 23 lines. 2. Each line is non-empty and contains no whitespace.
3. `JOBS` in `task_queue.py` contains `"review"`. 4. `JOBS` is a tuple of strings.
5. The 23 lines match the expected list exactly (assert each line by index).

## Loading the module in tests
```python
import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "local-coder" / "task_queue.py"
_SPEC = importlib.util.spec_from_file_location("task_queue_under_test", _PATH)
assert _SPEC is not None and _SPEC.loader is not None
tq = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = tq
_SPEC.loader.exec_module(tq)
```

## Done when
Every command under `checks` passes.
