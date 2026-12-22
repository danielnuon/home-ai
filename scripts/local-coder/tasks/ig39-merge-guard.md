---
id: ig39-merge-guard
kind: feature
risk: R2
priority: 5
steps: 70
minutes: 45
data_class: public
depends_on: [ig38-main-rules-read]
allowed_paths:
  - scripts/local-coder/github_client.py
  - tests/aiplatform/test_factory_github_merge.py
  - tests/aiplatform/test_factory_merge_guards.py
  - tests/aiplatform/test_review_metadata.py
checks:
  - python -m pytest -q tests/aiplatform/test_remote_merge_guard.py tests/aiplatform/test_remote_merge_policy.py tests/aiplatform/test_remote_merge_drift.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_merge_guards.py tests/aiplatform/test_review_metadata.py tests/aiplatform/test_ig38_main_rules.py tests/aiplatform/test_factory_contracts.py
  - ruff check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_merge_guards.py tests/aiplatform/test_review_metadata.py
  - ruff format --check scripts/local-coder/github_client.py tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_merge_guards.py tests/aiplatform/test_review_metadata.py
---
# Recheck main's protected list and the head right before a merge

## Goal
In class `GitHub` of scripts/local-coder/github_client.py, split `merge` in two and guard it. Leave the docstring of `merge` as it is.
1. Move the current body of `merge` unchanged into `_put_merge(self, number: int, sha: str) -> str`.
2. `merge` becomes `self._guard_merge(number, sha)` then `return self._put_merge(number, sha)`.
3. `_guard_merge(self, number: int, sha: str) -> None` does this in order and raises `GitHubError(200, <text>)` on the first problem:
   - `_number(number)` is not in `self._heads`: "pull request was not opened by this client".
   - `base = self.main_sha()`; `patterns = self._main_patterns(base)`.
   - `self.pr_head(number) != sha`: "head changed before merge".
   - `diffcheck.protected_hits(self.pr_files(number), patterns)` is not empty: "protected path in pull request". Do not put the paths in the message.
   - Read again: `self.pr_head(number) != sha` or `self.main_sha() != base`: "main or head changed before merge".

The tests in test_remote_merge_guard.py, test_remote_merge_policy.py and test_remote_merge_drift.py are red today and must turn green. Do not edit them.
Five older calls test only the PUT with a one-reply fake. Change just the method name in these calls to `_put_merge` and nothing else: three `client.merge(9, ...)` in tests/aiplatform/test_factory_github_merge.py, one `gh.merge(7, _SHA)` in tests/aiplatform/test_factory_merge_guards.py, one `gh.merge(5, ...)` in tests/aiplatform/test_review_metadata.py. Without this, two of them would pass for the wrong reason.

## Read only these
- `sed -n '/    def merge(/,/^def _review_target/p' scripts/local-coder/github_client.py`
- `grep -n '[.]merge(' tests/aiplatform/test_factory_github_merge.py tests/aiplatform/test_factory_merge_guards.py tests/aiplatform/test_review_metadata.py`
- `sed -n 90,140p tests/aiplatform/test_remote_merge_guard.py`

## Boundaries
Only the listed paths. Standard library only. No network, no real token, only made-up values. Never edit tests/aiplatform/test_factory_contracts.py. Keep every existing public docstring, signature and constant: they are pinned. New names start with `_` unless this spec says otherwise. No error message may hold the token or a response body.

## Done when
All checks pass.
