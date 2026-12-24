---
id: fw4-ci-report
kind: feature
risk: R2
priority: 7
steps: 90
minutes: 60
data_class: public
depends_on: [fw2b-main-from-github]
gates: [done:wp7-failed-jobs]
allowed_paths:
  - scripts/local-coder/ci_report.py
  - scripts/local-coder/factory_pass.py
  - tests/aiplatform/test_fw4_ci_report.py
checks:
  - python -m pytest -q tests/aiplatform/test_fw4_ci_report.py tests/aiplatform/test_fw2_run.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/ci_report.py scripts/local-coder/factory_pass.py tests/aiplatform/test_fw4_ci_report.py
  - ruff format --check scripts/local-coder/ci_report.py scripts/local-coder/factory_pass.py tests/aiplatform/test_fw4_ci_report.py
  - mypy --follow-imports=silent scripts/local-coder/ci_report.py scripts/local-coder/factory_pass.py
  - pydoclint scripts/local-coder/ci_report.py scripts/local-coder/factory_pass.py
---
# Factory pass: tell a work item that CI failed on its branch

## Goal
1. Write the body of `report` in scripts/local-coder/ci_report.py, exactly as its docstring says. Delete its `_ = ...` and `_not_written(...)` lines, then `_not_written` and the NoReturn import. Private helpers are fine. Import `integrator` inside the function.
2. In `_main` of scripts/local-coder/factory_pass.py, after the lines of `run` are printed, print each line of `ci_report.report(queue, main_green, check_state, failed_jobs)`. `main_green` is the function `_main` already has. `check_state` and `failed_jobs` are small inner functions that build `github_client.GitHub` the way `main_green` does and call the method of the same name, so a switched-off pass never reads the keychain. Change nothing else in that file.

## Tests
Create tests/aiplatform/test_fw4_ci_report.py. Load the module by path as `_load` does. Use tmp_path, made-up ids and fakes that record their calls. A helper writes status.json as {"tasks": [...]}, ledger.json in the shape `load_ledger` documents, the switch and the item folder.
- No switch, or a symbolic link named factory.enabled: [], and no fake is called. Main not green: [], and only main_green is called.
- "failure" with ["test"]: ci.json is exactly {"version": 1, "sha": <sha>, "jobs": ["test"]}, the line is "ci: <item> failed", and no temporary file is left. A second pass adds no line and does not rewrite the file (same inode).
- "failure" with []: jobs is ["other"].
- A new head: the file is replaced and names the new sha.
- "success" with no file, or with a file about another sha: nothing written. With a file about this sha: jobs becomes [] and the line says passed. "pending" and "missing" write nothing.
- Two tasks of one item, pull requests 5 and 9, both failed: only the sha of 9 is asked about and written, in either order in status.json.
- Skipped, with check_state never called: state "pending", review "changes", no number in prs, already in merges, no work_item, work_item "../x" and "a\n", a short sha.
- The item folder missing, or a symbolic link to another folder: nothing is written there. work itself a symbolic link: the same.
- ci.json a symbolic link to a file outside: the outside file keeps its text, and ci.json becomes a regular file.
- failed_jobs raising for one item: "ci: <item> not recorded", its marker text is in no line, and the next item is still written. main_green raising, and a malformed status.json: ["ci: not recorded"].

## Read only these
- `sed -n '/^SWITCH/,$p' scripts/local-coder/ci_report.py`
- `sed -n '/^def _main/,$p' scripts/local-coder/factory_pass.py`
- `sed -n '/^def load_ledger/,/^def save_ledger/p' scripts/local-coder/integrator.py`
- `sed -n '/^def _load/,/^def _contract/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
