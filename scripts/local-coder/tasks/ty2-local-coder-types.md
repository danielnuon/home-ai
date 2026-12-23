---
id: ty2-local-coder-types
kind: fix
risk: R2
priority: 3
steps: 70
minutes: 40
data_class: public
gates: [done:ty1-queue-types]
allowed_paths:
  - scripts/local-coder/diffcheck.py
  - scripts/local-coder/verdict.py
  - scripts/local-coder/shim.py
  - scripts/local-coder/github_client.py
  - Makefile
checks:
  - mypy --follow-imports=silent scripts/local-coder/diffcheck.py scripts/local-coder/verdict.py scripts/local-coder/shim.py scripts/local-coder/github_client.py
  - ruff check scripts/local-coder/diffcheck.py scripts/local-coder/verdict.py scripts/local-coder/shim.py scripts/local-coder/github_client.py
  - ruff format --check scripts/local-coder/diffcheck.py scripts/local-coder/verdict.py scripts/local-coder/shim.py scripts/local-coder/github_client.py
  - python -m pytest -q tests/aiplatform/test_factory_contracts.py tests/aiplatform/test_factory_parse_diff.py tests/aiplatform/test_factory_is_test_file.py tests/aiplatform/test_factory_verdict.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_github_pr.py
  - grep -q "mypy --follow-imports=silent scripts/local-coder/" Makefile
---
# Type-check the queue's scripts in CI

## Goal
CI runs `mypy` only on `src/`, so type errors in scripts/local-coder/ go unseen until a queue task's own mypy check fails on code it never touched. Fix the 19 type errors in four files, then make `make lint` type-check every script in scripts/local-coder/ except run.py, which needs the mini-swe-agent packages that CI doesn't install.

1. Type-only fixes, no change in behaviour, no docstring or name changes (test_factory_contracts.py pins names, docstrings and parameter names; never edit it):
   - diffcheck.py lines 62 and 102, and verdict.py (12 places): bare `dict` becomes `dict[str, Any]` (import `Any` from typing if missing).
   - verdict.py lines 108 and 185 return `Any` where `str` is declared: wrap the value in `str(...)`.
   - shim.py line 38: `Popen` becomes `Popen[bytes]` or `Popen[str]`, matching how it is opened (read the call).
   - github_client.py lines 426 and 428: the value can be None. Bind it to a local variable, and if it is not a list, treat it as empty, exactly as the surrounding code would on an empty list.
2. In the Makefile's `lint` target, right after the line `uv run mypy`, add one line:
   `uv run mypy --follow-imports=silent $(filter-out scripts/local-coder/run.py,$(wildcard scripts/local-coder/*.py))`
   Change nothing else in the Makefile.

Run `mypy --follow-imports=silent` on all the files that line covers before you submit. If a file other than these four fails, stop and report its name in your final message; do not edit it.

## Read only these
- `mypy --follow-imports=silent scripts/local-coder/diffcheck.py scripts/local-coder/verdict.py scripts/local-coder/shim.py scripts/local-coder/github_client.py`
- `sed -n 30,45p scripts/local-coder/shim.py`
- `sed -n 415,435p scripts/local-coder/github_client.py`
- `sed -n 44,52p Makefile`

## Boundaries
Only the listed paths. No network, no new packages.

## Done when
All checks pass.
