---
id: vg2-run-gates
kind: feature
risk: R1
priority: 4
steps: 80
minutes: 50
data_class: public
depends_on: [vg1-gate-commands]
allowed_paths:
  - scripts/local-coder/verify_gates.py
  - tests/aiplatform/test_vg2_run_gates.py
checks:
  - python -m pytest -q tests/aiplatform/test_vg2_run_gates.py tests/aiplatform/test_vg1_gate_commands.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/verify_gates.py tests/aiplatform/test_vg2_run_gates.py
  - ruff format --check scripts/local-coder/verify_gates.py tests/aiplatform/test_vg2_run_gates.py
  - mypy --follow-imports=silent scripts/local-coder/verify_gates.py
  - pydoclint scripts/local-coder/verify_gates.py
---
# Queue gates: `run_gates`

## Goal
Write the body of `run_gates` in scripts/local-coder/verify_gates.py, exactly as its docstring says, then delete `_not_written` (nothing calls it any more) and the `NoReturn` import if unused. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only (`json`); import `gates` and `diffcheck` inside the function, as `red_command` does. Keep the function under ruff's complexity limit by moving each step into a private helper (`_diff_step`, `_red_step`, `_mutation_step`) that returns `(failed: bool, text: str | None)`.

Create tests/aiplatform/test_vg2_run_gates.py. Load the module as tests/aiplatform/test_vg1_gate_commands.py does and reuse the same kind of inline diff helpers. Use a fake runner that records `(command, on_base, timeout_s)` calls and returns canned `(exit_code, output)` pairs, and a `read_report` that returns canned text or raises `OSError`. Pytest summaries for the red check look like `"== 2 failed in 0.10s =="`. Tests (each asserts both the bool and the exact note or a precise substring):
- A clean patch with no red flag and a non-code kind: `(True, "")`, and the runner is never called.
- A patch touching `config/factory/x.txt` with protected text `"config/factory/\n"`, risk R1: fails with a note starting `"gate: touches protected paths"`; the runner is never called. The same patch with risk R2 passes and the note ends with `"R2: waits for independent review"`.
- Protected text `"../x\n"` fails with exactly `"protected list refused"`, even with `modes={"diff": "advisory", "red": "advisory", "mutation": "advisory"}`.
- With `modes["diff"] == "advisory"`, the protected-path problem passes and appears in the note prefixed `"advisory "`.
- Red check: `{"red": "true"}` and a patch creating a test file; the runner gets `on_base=True` and `timeout_s == verify_gates.RED_TIMEOUT_S`; `(1, "== 2 failed in 0.1s ==")` passes with note `"red check: 2 failed on the base"`; `(0, "== 2 passed in 0.1s ==")` fails with `"red check: exit 0, want 1"`; red flag with no created test file fails with `"red check: no new test file"`.
- Mutation: kind feature, a src change and an allowed test file; runner gets `on_base=False` and `verify_gates.MUTATION_TIMEOUT_S`. Report `{"passed": true, "score": 0.92, "min": 0.8}` gives note containing `"mutation: score 0.92"`; `{"passed": false, "score": 0.6, "min": 0.8}` with the default modes (advisory) passes with `"advisory mutation: score 0.6 under 0.8"`, and with `modes={"diff": "enforce", "red": "enforce", "mutation": "enforce"}` fails with `"mutation: score 0.6 under 0.8"`; exit 124 gives `"mutation: timed out"`; `read_report` raising OSError, invalid JSON, and `{"score": 1}` (no `passed`) each give `"mutation: no report"`.
- An enforced red failure stops the run: the runner is called once and the mutation step never runs.
- Runner output never reaches the note: a runner returning output `"SECRET-OUTPUT"` with any result leaves the note without that text.
- A note longer than `verify_gates.NOTE_CAP` is cut to exactly that length (build one with many protected paths in advisory mode).

## Read only these
- `sed -n 1,140p scripts/local-coder/verify_gates.py`
- `sed -n '/^def gate_problems/,/^def mutation_args/p' scripts/local-coder/gates.py`
- `sed -n '/^def red_ok/,/^def _summary_counts/p' scripts/local-coder/diffcheck.py`
- `sed -n 1,40p tests/aiplatform/test_vg1_gate_commands.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
