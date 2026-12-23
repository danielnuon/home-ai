---
id: vg1-gate-commands
kind: feature
risk: R1
priority: 4
steps: 60
minutes: 40
data_class: public
depends_on: [qg3-gate-fixes]
allowed_paths:
  - scripts/local-coder/verify_gates.py
  - tests/aiplatform/test_vg1_gate_commands.py
checks:
  - python -m pytest -q tests/aiplatform/test_vg1_gate_commands.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/verify_gates.py tests/aiplatform/test_vg1_gate_commands.py
  - ruff format --check scripts/local-coder/verify_gates.py tests/aiplatform/test_vg1_gate_commands.py
  - mypy --follow-imports=silent scripts/local-coder/verify_gates.py
  - pydoclint scripts/local-coder/verify_gates.py
---
# Queue gates: `red_command` and `mutation_command`

## Goal
Write the bodies of `red_command` and `mutation_command` in scripts/local-coder/verify_gates.py, exactly as their docstrings say. Delete only those functions' `_ = ...` and `_not_written(...)` lines and their `# noqa: DOC502 ...` comment if they have one. Do not change any docstring, signature or constant: tests/aiplatform/test_factory_contracts.py pins them. Never edit that pin test. Standard library only. Import the sibling modules inside the function bodies (`import diffcheck`, `import gates`), the way scripts/local-coder/gates.py does. Leave `_not_written` defined: `run_gates` still calls it.

Create tests/aiplatform/test_vg1_gate_commands.py. Load the module the way tests/aiplatform/test_factory_contracts.py does: copy its `LOCAL_CODER` and `sys.path.insert` lines, then `import verify_gates`. Write small unified diffs inline as strings (a helper `_created(path, lines)` that returns a `--- /dev/null` / `+++ b/<path>` diff with one `@@ -0,0 +1,N @@` hunk, and `_changed(path)` for a one-line change of an existing file). Tests:
- `red_command({"red": "true"}, patch creating tests/aiplatform/test_b.py and tests/aiplatform/test_a.py)` returns `"python -m pytest -q -p no:cacheprovider tests/aiplatform/test_a.py tests/aiplatform/test_b.py"` (sorted).
- `"True"` and `True` count as true too; `{}`, `{"red": "false"}` and `{"red": "no"}` return None even when the patch creates a test file.
- A changed (not created) test file is not included; a created non-test file (`src/aiplatform/x.py`) is not included.
- `{"red": "true"}` with a patch that creates no test file raises ValueError.
- `mutation_command({"kind": "feature", "allowed_paths": ["src/aiplatform/x.py", "tests/aiplatform/test_x.py"]}, patch changing src/aiplatform/x.py)` returns a string that starts with `"python " + verify_gates.MUTATE_SCRIPT + " "` and whose `shlex.split` after the first two words equals `gates.mutation_args("feature", patch, [...same list...], verify_gates.MUTATION_REPORT)`.
- `kind: "test"` and a missing `kind` return None; missing `allowed_paths` returns None.
- A code task names its tests in `tests`: `{"kind": "feature", "allowed_paths": ["src/aiplatform/x.py"], "tests": ["tests/aiplatform/test_x.py"]}` gives the same command as the two paths in `allowed_paths`; without `tests` it returns None.
- The test-command argument survives quoting: `shlex.split(cmd)` contains `"python -m pytest -q -x tests/aiplatform/test_x.py"` as one item.

## Read only these
- `sed -n 1,90p scripts/local-coder/verify_gates.py`
- `sed -n '/^def mutation_args/,$p' scripts/local-coder/gates.py`
- `grep -n "^def \|^class \|^    path\|^    created" scripts/local-coder/diffcheck.py`
- `sed -n 1,25p tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values.

## Done when
All checks pass.
