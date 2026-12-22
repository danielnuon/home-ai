---
id: ig37-network-error
kind: feature
risk: R2
priority: 5
steps: 60
minutes: 40
data_class: public
allowed_paths:
  - scripts/local-coder/integrator.py
  - tests/aiplatform/test_ig37_network_error.py
checks:
  - python -m pytest -q tests/aiplatform/test_ig37_network_error.py tests/aiplatform/test_factory_integrator_main.py tests/aiplatform/test_integrator_progress.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/integrator.py tests/aiplatform/test_ig37_network_error.py
  - ruff format --check scripts/local-coder/integrator.py tests/aiplatform/test_ig37_network_error.py
  - mypy --follow-imports=silent scripts/local-coder/integrator.py
---
# Keep the integrator's pass going after a network error

## Goal
Review finding: `github_client.urllib_transport` raises OSError when the connection drops. `main` in scripts/local-coder/integrator.py catches only GitHubError, so one dropped connection ends the pass and a PR number recorded by that task is never saved.
In `main`, change only the `except github_client.GitHubError as exc:` line in the task loop to catch `(github_client.GitHubError, OSError)`. Do not touch any docstring or signature: they are pinned. `save_ledger` stays outside the `try`, so a failed save still ends the pass.
Create tests/aiplatform/test_ig37_network_error.py, copying the module loading at the top of tests/aiplatform/test_integrator_progress.py. Always replace `integrator.GitHub`, `github_client.token_from_keychain` and `github_client.urllib_transport` with fakes before calling `main`, and patch `step`. Use two approved rows t1 and t2 (branch local/<id>, 40-hex sha, risk R0) and a patterns file with `config/`. Tests:
- `step` records `ledger["prs"]["t1"] = 17` then raises OSError("GitHub request failed") for t1 and returns `Decision("hold", "waiting for ci")` for t2: `main` returns 1, step ran for t1 then t2, the saved ledger has prs t1 = 17, and stdout has "t1: GitHub request failed" and "t2: hold (waiting for ci)".
- `step` raises RuntimeError("bug") for t1: `main` raises it and t2 never runs.
- `save_ledger` patched to raise OSError("disk full") on t1: `main` raises it and t2 never runs.

## Read only these
- `sed -n 1,22p tests/aiplatform/test_integrator_progress.py`
- `sed -n '/^def main/,$p' scripts/local-coder/integrator.py`
- `sed -n 84,150p tests/aiplatform/test_integrator_progress.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py.

## Done when
All checks pass.
