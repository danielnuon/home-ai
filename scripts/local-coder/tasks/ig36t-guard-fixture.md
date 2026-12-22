---
id: ig36t-guard-fixture
kind: tests
risk: R0
priority: 6
steps: 60
minutes: 40
data_class: public
depends_on: [ig35t-shifting-base]
allowed_paths:
  - tests/aiplatform/test_remote_merge_guard.py
  - tests/aiplatform/test_remote_merge_drift.py
  - tests/aiplatform/test_remote_merge_policy.py
checks:
  - python -m pytest --collect-only -q tests/aiplatform/test_remote_merge_guard.py tests/aiplatform/test_remote_merge_policy.py tests/aiplatform/test_remote_merge_drift.py
  - python -m pytest -q --tb=line tests/aiplatform/test_remote_merge_guard.py tests/aiplatform/test_remote_merge_policy.py tests/aiplatform/test_remote_merge_drift.py; test $? -eq 1
  - python -m pytest -q tests/aiplatform/test_remote_merge_guard.py -k fake_answers
  - ruff check tests/aiplatform/test_remote_merge_guard.py tests/aiplatform/test_remote_merge_drift.py tests/aiplatform/test_remote_merge_policy.py
  - ruff format --check tests/aiplatform/test_remote_merge_guard.py tests/aiplatform/test_remote_merge_drift.py tests/aiplatform/test_remote_merge_policy.py
---
# Make the fake GitHub in the remote merge tests answer real requests

## Goal
Review findings: the fake transport cannot serve the real client, so the tests could never pass on a correct implementation, or would pass for the wrong reason.
1. In tests/aiplatform/test_remote_merge_guard.py, `Remote.__call__` compares the files URL with `url.endswith("/pulls/7/files")`. The real client asks for `/pulls/7/files?per_page=100&page=1`. Compare `url.partition("?")[0]` instead.
2. tests/aiplatform/test_remote_merge_drift.py has its own copy of `Remote`, `client` and the constants, and that copy lacks `changed_files`, so `pr_head` always raises and a drift test would pass without any drift check. Delete the copy, the sys.path and importlib lines and the now unused imports. Use `from tests.aiplatform.test_remote_merge_guard import HEAD, Remote, client, ghc`.
3. In both `BaseDriftRemote` and `HeadDriftRemote`, use the same `url.partition("?")[0]` comparison.
4. Add `test_fake_answers_the_real_client` to tests/aiplatform/test_remote_merge_guard.py: with `gh = client(Remote())`, `gh.pr_head(7) == HEAD` and `gh.pr_files(7) == ["docs/plain.md"]` and `gh.main_sha() == BASE`. This test passes today.
5. In tests/aiplatform/test_remote_merge_policy.py the `policy` cases say `"size": 10`, but `b"config/\n"` is 8 bytes, so each case has two faults and a size check alone would pass them all. Change every `"size": 10` to `"size": 8`. Leave the `True` and `999` cases as they are.
Keep every other test and assertion. The merge tests stay red (pytest exit 1) until the reviewer writes the guard. Do not change github_client.py.

## Read only these
- `sed -n 1,95p tests/aiplatform/test_remote_merge_guard.py`
- `sed -n 78,150p tests/aiplatform/test_remote_merge_drift.py`
- `grep -n '"size"' tests/aiplatform/test_remote_merge_policy.py`

## Boundaries
Only the listed paths. No network, no new packages, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py.

## Done when
All checks pass.
