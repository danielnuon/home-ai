---
id: vg4-report-faults
kind: fix
risk: R2
priority: 1
steps: 45
minutes: 30
data_class: public
depends_on: [vg2-run-gates]
allowed_paths:
  - scripts/local-coder/verify_gates.py
  - tests/aiplatform/test_vg4_report_faults.py
checks:
  - python -m pytest -q tests/aiplatform/test_vg4_report_faults.py tests/aiplatform/test_vg2_run_gates.py tests/aiplatform/test_vg1_gate_commands.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/verify_gates.py tests/aiplatform/test_vg4_report_faults.py
  - ruff format --check scripts/local-coder/verify_gates.py tests/aiplatform/test_vg4_report_faults.py
  - mypy --follow-imports=silent scripts/local-coder/verify_gates.py
  - pydoclint scripts/local-coder/verify_gates.py
---
# Queue gates: a bad mutation report must not fail an advisory gate or crash

## Goal
`_read_mutation_report` in scripts/local-coder/verify_gates.py reads a report that sandboxed code wrote, so its text can be anything. A review found four faults. Change only that function (and add one small private helper if ruff's complexity limit needs it). Change no public docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that test.

1. `"mutation: no report"` fails the attempt in advisory mode too. It may fail only when `mode == "enforce"`: return `(True, "mutation: no report")` when enforced, else `(False, "advisory mutation: no report")`.
2. A report of `5` or `null` raises TypeError, and `"[" * 100000` raises RecursionError. Both are "no report". Catch `(ValueError, RecursionError)` from `json.loads`, and treat anything that is not a dict as no report.
3. `{"passed": "false"}` counts as a pass. `passed` must be a real boolean (`isinstance(report.get("passed"), bool)`), else it is "no report".
4. `score` and `min` go into the note whatever they are. Each must be an int or a float and not a bool, else print `?` in its place.

Everything else stays: `"mutation: score 0.92"` for a pass, `"mutation: score 0.6 under 0.8"` when it fails (with `"advisory "` in front when not enforced).

There is no git in this sandbox. Edit existing files in place with small replacements; never rewrite a file you have only partly read.

## Tests
Create tests/aiplatform/test_vg4_report_faults.py. Load the module and copy the `_changed` helper the way tests/aiplatform/test_vg2_run_gates.py does. Call `run_gates` with front `{"kind": "feature", "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"]}`, a one-line change of src/aiplatform/x.py, protected text `""`, a runner returning `(0, "")` and a `read_report` returning the text below.
- Each of `""`, `"5"`, `"null"`, `"[]"`, `"[" * 100000`, `'{"score": 1}'`, `'{"passed": "false", "score": 0.1}'`, `'{"passed": null}'`, `'{"passed": 1}'`, and a `read_report` that raises OSError: with the default modes the result is `(True, "advisory mutation: no report")`; with `modes={"diff": "enforce", "red": "enforce", "mutation": "enforce"}` it is `(False, "mutation: no report")`. Parametrize.
- `'{"passed": false, "score": "SECRET", "min": true}'` gives exactly `(True, "advisory mutation: score ? under ?")`; `'{"passed": true, "score": "SECRET"}'` gives `(True, "mutation: score ?")`.
- Exit code 124 with the default modes gives `(True, "advisory mutation: timed out")`.
- Red check in advisory mode: front `{"red": "true"}`, a patch creating tests/aiplatform/test_a.py (copy the `_created` helper), a runner returning `(0, "== 2 passed in 0.1s ==")` and `modes={"diff": "enforce", "red": "advisory", "mutation": "advisory"}` gives exactly `(True, "advisory red check: exit 0, want 1")`.

## Read only these
- `sed -n '/^def _mutation_step/,/^def run_gates/p' scripts/local-coder/verify_gates.py`
- `sed -n 1,60p tests/aiplatform/test_vg2_run_gates.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
