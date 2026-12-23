---
id: fw2-run
kind: feature
risk: R2
priority: 6
steps: 80
minutes: 60
data_class: public
depends_on: [fw1-due-validation]
allowed_paths:
  - scripts/local-coder/factory_pass.py
  - tests/aiplatform/test_fw2_run.py
checks:
  - python -m pytest -q tests/aiplatform/test_fw2_run.py tests/aiplatform/test_fw1_due_validation.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/factory_pass.py tests/aiplatform/test_fw2_run.py
  - ruff format --check scripts/local-coder/factory_pass.py tests/aiplatform/test_fw2_run.py
  - mypy --follow-imports=silent scripts/local-coder/factory_pass.py
  - pydoclint scripts/local-coder/factory_pass.py
---
# Factory pass: integrate, then validate, only when switched on

## Goal
Write the body of `run` in scripts/local-coder/factory_pass.py, exactly as its docstring says. Delete only that function's `_ = ...` and `_not_written(...)` lines and, where present, its `# noqa: DOC502 ...` comment. It is the last stub: delete `_not_written` and the NoReturn import too. Then add a private `_main() -> int` and the `if __name__ == "__main__"` block. `_main` takes the queue folder and the checkout as two arguments, reads the installed commit from `validator.COMMIT_FILE` ("" when missing), runs git with `subprocess.run(["git", "-C", checkout, *args], capture_output=True, text=True, timeout=60)` (a non-zero exit is an OSError with no output in it), and prints each line of `run`. `main_green` builds `github_client.GitHub(REPO, github_client.token_from_keychain(), github_client.urllib_transport)` and returns whether `check_state(main_sha())` is "success"; build it inside that function, so a switched-off pass never reads the keychain. Import integrator, validator and github_client inside `_main`.

## Tests
Create tests/aiplatform/test_fw2_run.py. Load the module by path as `_load` does. Use tmp_path and fakes that record their calls.
- No switch file: ["factory: off"], and git, main_green, integrate and validate are never called. A symbolic link or a folder named factory.enabled counts as off.
- On and green: integrate gets exactly the documented arguments, and never --allow-r1.
- Not green, and main_green raising: integrate isn't called, and the validation still runs when due.
- integrate returning 1 and raising give "integrate: failed"; the marker text of the exception is in no line, and the validation still runs.
- validate gets --queue and --main-sha; a non-zero code and an exception give "validate: failed". Not due adds no line.
- Running the file as a program on an empty queue folder prints "factory: off" and exits 0.

## Read only these
- `sed -n '/^def run/,$p' scripts/local-coder/factory_pass.py`
- `sed -n '/^def token_from_keychain/,/^def _read_token/p;/    def check_state/,/"""$/p' scripts/local-coder/github_client.py`
- `sed -n '/^def _commit/,/^def /p' scripts/local-coder/validator.py`
- `sed -n '/^def _load/,/^def _contract/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
