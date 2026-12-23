---
id: ig42t-stale-head
kind: tests
risk: R2
priority: 5
steps: 40
minutes: 25
data_class: public
depends_on: [ig39-merge-guard]
allowed_paths:
  - tests/aiplatform/test_remote_merge_drift.py
checks:
  - python -m pytest -q tests/aiplatform/test_remote_merge_drift.py
  - test "$(grep -c '^def test_' tests/aiplatform/test_remote_merge_drift.py)" -eq 5
  - ruff check tests/aiplatform/test_remote_merge_drift.py
  - ruff format --check tests/aiplatform/test_remote_merge_drift.py
---
# Put back the test for a head that moved before the merge started

## Goal
Review finding: the task ig36t-guard-fixture deleted `test_head_drift_raises_no_put` along with the copied fake. Without it, nothing proves that the merge compares the pull request with the reviewed commit. A guard that only compared two later reads with each other would pass.

In tests/aiplatform/test_remote_merge_drift.py add two tests after the import lines. Both use the imported `Remote`, `client`, `HEAD` and `ghc`.
1. `test_head_drift_raises_no_put`: `remote = Remote()`, then `remote.head = "d" * 40`, then `gh = client(remote)`. `gh.merge(7, HEAD)` raises `ghc.GitHubError`, and no call in `remote.calls` has method "PUT".
2. `test_unchanged_head_merges`: the same without changing `remote.head`. `gh.merge(7, HEAD)` returns, and exactly one call in `remote.calls` has method "PUT".
Change nothing else in the file.

## Read only these
- `sed -n 1,32p tests/aiplatform/test_remote_merge_drift.py`
- `sed -n 78,92p tests/aiplatform/test_remote_merge_guard.py`

## Boundaries
Only the listed path. No network, no new packages, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py.

## Done when
All checks pass.
