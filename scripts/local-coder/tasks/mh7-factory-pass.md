---
id: mh7-factory-pass
kind: feature
risk: R2
priority: 7
steps: 55
minutes: 40
data_class: public
depends_on: [mh5-watch, mh6-rerun-failed]
gates: [done:fw4-ci-report]
allowed_paths:
  - scripts/local-coder/factory_pass.py
  - tests/aiplatform/test_mh7_factory_pass.py
checks:
  - python -m pytest -q tests/aiplatform/test_mh7_factory_pass.py tests/aiplatform/test_fw2_run.py tests/aiplatform/test_fw4_ci_report.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/factory_pass.py tests/aiplatform/test_mh7_factory_pass.py
  - ruff format --check scripts/local-coder/factory_pass.py tests/aiplatform/test_mh7_factory_pass.py
  - mypy --follow-imports=silent scripts/local-coder/factory_pass.py
  - pydoclint scripts/local-coder/factory_pass.py
---
# Factory pass: watch main

## Goal
In `_main` of scripts/local-coder/factory_pass.py, after the lines of `ci_report.report` are printed, print each line of `main_heal.watch(queue, tools, datetime.now(UTC))`. Build `tools` in a private function `_tools(checkout)` that returns a `main_heal.Tools`:
- One `github_client.GitHub` is made on first use and kept, so a switched-off pass never reads the keychain, and `open_pr` and `merge` share one client (`merge` refuses a pull request another client opened).
- `history` is its `_main_history`, `rerun` its `rerun_failed`; `failed_jobs`, `check_state`, `open_pr` and `merge` are the methods of those names.
- `push_revert` is `lambda shas: main_heal.push_revert(git, shas)` with the `git` that `_main` already has, but with a timeout of 300 seconds.
Import main_heal inside `_main`. Then replace the paragraph of the module docstring that starts "``main_watch.response`` still needs a reader" with: "While ``main``'s newest commit is not green, :func:`run` merges nothing and ``main_heal`` repairs it." Change nothing else.

## Tests
Create tests/aiplatform/test_mh7_factory_pass.py.
Load factory_pass by path as `_load` in tests/aiplatform/test_factory_contracts.py does.
- Run as a program on an empty queue folder: prints "factory: off", exits 0.
- `_tools` with `github_client.token_from_keychain` patched to raise: making the tools raises nothing; calling `history` raises.
- With `token_from_keychain` and `GitHub` patched by fakes: all calls together make one client, and each tool calls the method named above with the arguments it got.
- `_main` with the switch on, `ci_report.report` patched to return ["ci: x failed"] and `main_heal.watch` patched to return ["main: green again"]: both lines are printed, in that order, and `watch` got the queue folder and an aware time.

## Read only these
- `sed -n '/^def _main/,$p' scripts/local-coder/factory_pass.py`
- `sed -n 1,30p scripts/local-coder/factory_pass.py`
- `sed -n '/^class Tools/,/^def _not_written/p;/^def next_step/,+3p' scripts/local-coder/main_heal.py`
- `sed -n '/^def _load/,/^def _contract/p' tests/aiplatform/test_factory_contracts.py`

## Boundaries
Only the listed paths. Never edit a pin test (tests/aiplatform/test_pivot_contracts.py, tests/aiplatform/test_factory_contracts.py) or anything it pins: docstrings, signatures and constants stay as they are. No network, no new packages, only made-up values. This touches a protected path: an independent reviewer reads every line.

## Done when
All checks pass.
