---
id: qg1-gate-problems
kind: feature
risk: R1
priority: 6
steps: 70
minutes: 45
data_class: public
gates: [qgates-merged]
allowed_paths:
  - scripts/local-coder/gates.py
  - tests/aiplatform/test_qg1_gate_problems.py
checks:
  - python -m pytest -q tests/aiplatform/test_qg1_gate_problems.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/gates.py tests/aiplatform/test_qg1_gate_problems.py
  - ruff format --check scripts/local-coder/gates.py tests/aiplatform/test_qg1_gate_problems.py
  - mypy --follow-imports=silent scripts/local-coder/gates.py
  - pydoclint scripts/local-coder/gates.py
---
# Factory gates: `gate_problems`

## Goal
Write the body of `gate_problems` in scripts/local-coder/gates.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and its `# noqa: DOC502 ...` comment. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Leave `_not_written` defined (another function still calls it). Import diffcheck inside the function the way the other scripts in scripts/local-coder do (`import diffcheck` works because the tests put scripts/local-coder on sys.path; copy the sys.path line from the top of tests/aiplatform/test_factory_contracts.py into your test).

Create tests/aiplatform/test_qg1_gate_problems.py with these tests, building small unified diffs by hand as strings (made-up paths such as src/demo/a.py):
- A diff adding one line to src/demo/a.py with patterns "scripts/local-coder/" gives [].
- A diff touching scripts/local-coder/run.py with that pattern gives ["touches protected paths: scripts/local-coder/run.py"].
- Two protected files give one problem listing both, sorted, joined by ", ".
- A diff creating scripts/local-coder/new.py (old side /dev/null) counts as protected.
- A diff removing a `def test_x` function from tests/demo/test_a.py gives a problem starting "weakens tests: ".
- With risk "R2", the protected diff and the weakening diff give [].
- A risk of "R9" behaves like R1.
- Weakening problems come before the protected-path problem when both apply.
- protected_text "/etc\n" raises ValueError.
- Comment and blank lines in protected_text are ignored.

## Read only these
- `sed -n 1,60p scripts/local-coder/gates.py`
- `sed -n '/^def parse_diff/,/^    """$/p' scripts/local-coder/diffcheck.py`
- `sed -n '/^class FileDiff/,/^def /p' scripts/local-coder/diffcheck.py`
- `sed -n '/^def weakened_tests/,/^    """$/p' scripts/local-coder/diffcheck.py`
- `sed -n '/^def load_patterns/,/^    """$/p' scripts/local-coder/diffcheck.py`
- `sed -n '/^def protected_hits/,/^    """$/p' scripts/local-coder/diffcheck.py`
- `sed -n 1,30p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
