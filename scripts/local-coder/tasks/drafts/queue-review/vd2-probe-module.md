---
id: vd2-probe-module
kind: feature
risk: R2
priority: 30
steps: 70
minutes: 40
data_class: public
gates: [queue-fix-merged, done:dc4-red-check, done:vd2-probe-module, done:rj3-rework-spec, done:mu4-main]
depends_on: [dc4-red-check]
allowed_paths:
  - scripts/local-coder/task_queue.py
  - tests/aiplatform/test_queue_verify_diffcheck.py
checks:
  - python -m pytest -q tests/aiplatform/test_queue_verify_diffcheck.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_verify_diffcheck.py
  - ruff format --check scripts/local-coder/task_queue.py tests/aiplatform/test_queue_verify_diffcheck.py
---
# Diffcheck gates in `verify()`: weakened_tests and protected_hits

## Goal
Write the body of `verify()` in `scripts/local-coder/task_queue.py` to call
`diffcheck.weakened_tests` and `diffcheck.protected_hits` on the patch after the spec's
checks pass, and call `mutate.py` on the changed lines with the spec's test command.
Any failure is an attempt failure with a clear note. This is the factory's own quality gate
(spec v2 9.3.3, decision 259).

## Read only these
- `sed -n '/^def verify(/,/^def run_contained(/p' scripts/local-coder/task_queue.py` (the function you write).
- `sed -n '/^def weakened_tests(/,/^def protected_hits(/p' scripts/local-coder/diffcheck.py` (the functions you call).
- `sed -n '/^def changed_lines(/,/^def mutants(/p' scripts/local-coder/mutate.py` (the function you call).

## Rules
- Do not change any docstring, signature, constant or dataclass (pinned by
  `tests/aiplatform/test_factory_contracts.py`). In each function you write, remove only the
  `_ = (...)` and `_not_written(...)` lines. Keep `_not_written` itself while another function
  in the file still calls it; the task that writes the last body deletes it.
- Standard library only. No network, no new files other than the test file.
- Import `diffcheck` and `mutate` from `scripts.local-coder` inside the function (lazy import).
- After the spec's checks pass, run these in order:
  1. `diffcheck.weakened_tests(diff_text)` — if it returns a non-empty list, return
     `False, "weakened tests: " + "; ".join(weakened_paths)`.
  2. `diffcheck.protected_hits(diff_text, protected_paths)` — if it returns a non-empty list,
     return `False, "protected path hit: " + "; ".join(hit_paths)`.
     `protected_paths` is read from `config/factory/protected_paths.txt` (one pattern per line).
  3. `mutate.changed_lines(diff_text)` to get changed lines, then `mutate.score(changed, total)`
     to get a score. If score < 0.5, return `False, "mutation score too low: {:.3f}".format(score)`.
- The diff text is the patch file content: `(task_dir / "patch.diff").read_text()`.
- `total` is the total number of lines in the patch (len of diff_text.splitlines())).

## Tests to write
Build the test file `tests/aiplatform/test_queue_verify_diffcheck.py`. 1. A patch with a
`pytest.mark.skip` added to a test file returns `False` with "weakened tests" in the note.
2. A patch touching `scripts/local-coder/task_queue.py` returns `False` with "protected path
hit" in the note. 3. A patch with score 0.4 returns `False` with "mutation score too low".
4. A clean patch (no weakening, no protected hits, score >= 0.5) returns `True`.
5. An empty diff returns `True` (no checks to run).
6. `protected_paths.txt` with 23 lines is read correctly.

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
